# 上线到阿里云 ECS 的设计文档

日期：2026-12-22
状态：待批准

## 一、意图与为什么

把现有的 AI 对话应用（FastAPI + MySQL + Redis + Vite 前端）打包成容器，部署到华北2（北京）一台全新的 Ubuntu ECS（2 核 2 GiB），通过公网 IP 直接访问。用阿里云容器镜像服务（ACR）存镜像，GitHub Actions **手工触发**构建与部署，服务器执行 docker compose 更新。

目标是「能真实用起来」：小圈子拿到公网地址就能注册聊天，不必自己在本地跑。

## 二、目标 / 非目标 / 反目标

### 目标

1. `docker compose up -d` 一条命令在全新 ECS 上拉起完整应用（Nginx + 后端 + MySQL + Redis）。
2. GitHub Actions 手工触发：构建前后端两个镜像 → 推送 ACR → SSH 到 ECS 拉取并重启。
3. 数据库迁移（`alembic upgrade head`）作为部署流程里独立、可重复执行的一步，不在后端容器启动时跑。
4. 在 2 GiB 内存下稳定运行：MySQL 低内存调优、容器内存上限、2 GiB swap。
5. 密钥（DeepSeek key、JWT 密钥、数据库密码）不进 Git，通过服务器上的 `.env` 与 GitHub Secrets 管理。
6. 可回滚：镜像带标签，能指定上一版重新部署。

### 非目标（本次不做）

- 域名与 HTTPS（用户明确选择公网 IP + HTTP）
- 多台服务器 / 负载均衡
- 监控告警（Prometheus、云监控）
- 自动备份的定时任务（只提供手动备份命令）
- 自动伸缩

### 反目标（即使能跑也算失败）

- MySQL 或 Redis 的端口对公网开放。
- `.env`、密钥、`jwt_secret` 出现在 Git 历史或镜像里。
- 2 GiB 内存下 MySQL 被 OOM killer 杀掉且没有明显信号。
- 部署失败后无法快速回到上一版。
- 每次部署都重新装一遍依赖（构建慢到不可用）。

## 三、约束

- 服务器：阿里云 ECS，华北2（北京）F 可用区，Ubuntu，2 vCPU / 2 GiB，全新实例。
- 镜像仓库：阿里云 ACR（需新建命名空间与仓库，与 ECS 同地域）。
- 访问：公网 IP + HTTP，无域名、无证书。
- 现有代码：后端 FastAPI（`app.main:app`）、前端 Vite 构建产物、MySQL 8.4、Redis 7.4。
- 现有开发用 `docker-compose.yml` 保留不动，生产配置另起文件。

**关键约束（来自现有代码）**：后端 `OriginGuardMiddleware` 对**所有非 GET 请求**校验来源，否则 403。

**实现方式（2026-12-22 调整）**：改为**同 Host 比对** —— `Origin` 的主机名等于请求实际到达的 `Host` 即放行，忽略协议与端口。`APP_ORIGIN` 保留为**可选白名单**（Host 被代理/CDN 改写时兜底）。

**为什么这样改**：实际 ECS 的公网 IP **非固定**（按量实例重启后可能变化）。若写死 `APP_ORIGIN`，IP 一变登录/注册/发消息全部 403，且报错只有「请求来源不被允许」。同 Host 比对下 IP 或域名变化都自动适配，安全性不变（CSRF 防护的实质就是「来源与本服务同源」）。

## 四、考虑的方案

### A. 应用容器化 + Nginx 反向代理（采用）

后端 `uvicorn` 在容器内网 8000；前端构建成静态文件由 Nginx 托管；Nginx 把 `/api` 反代到后端。对外只暴露 Nginx 的 80 端口。MySQL/Redis 只在 compose 内网。
- 好处：同域（无 CORS）、`APP_ORIGIN` 只需一处；数据库不暴露公网；Nginx 内存占用极小。
- 代价：多一个容器与一份配置。

### B. 前后端各自暴露端口

前端跑 node 服务，后端暴露 8000。少一层 Nginx，但跨域、两个端口对外、node 常驻吃内存。**不采用**：2 GiB 下不划算，且扩大攻击面。

### C. 前后端合一镜像

后端用 `StaticFiles` 托管前端产物，一个容器。最省内存，但前后端部署耦合（前端改一行要重建后端镜像），构建需装 Node。**不采用**：部署耦合的代价大于省下的内存。

### 部署流程方案

- **仅在 main 合并时自动部署**：每次小修都会重启生产。**不采用**。
- **打 tag 部署**：可控但多一步。**不采用**（用户选手工）。
- **GitHub Actions 手工触发**（采用）：`workflow_dispatch` 输入可选镜像标签（默认 `latest`）。

**选择：A + 手工触发的 GitHub Actions。**

## 五、架构

```
公网 :80
   │
   ▼
┌──────────────────────────────────────────────┐
│ ECS (Ubuntu, 2C2G)  docker compose           │
│                                              │
│  ┌────────┐   /api    ┌──────────────┐       │
│  │ nginx  │──────────▶│ backend      │       │
│  │ :80    │           │ uvicorn:8000 │       │
│  │ 静态文件│           └──────┬───────┘       │
│  └────────┘                  │               │
│                              ├──▶ mysql:3306 │
│                              └──▶ redis:6379 │
│  仅 nginx 映射到宿主机 :80，其余仅内网        │
└──────────────────────────────────────────────┘

GitHub Actions（手工触发）
  build backend  ─┐
  build frontend ─┴─▶ push to ACR ─▶ SSH ECS: docker compose pull && up -d
                                     （先跑 alembic migrate）
```

## 六、容器与镜像

### 6.1 后端镜像（`backend/Dockerfile`）

多阶段不必要（Python 无编译产物），但用 slim 基础镜像 + 分层缓存：

```
FROM python:3.12-slim
- 安装构建期依赖：gcc（asyncmy/cryptography 需要）+ 运行期无
- COPY pyproject.toml → pip install 先装依赖（利用缓存层）
- COPY app/ alembic/ alembic.ini
- 非 root 用户运行
- CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
```

- `--workers 1`：2 GiB 内存下不开多进程。SSE 长连接由单 worker 的异步并发处理，够小圈子用。
- 需要 `curl` 或 python 健康检查（`/api/health`）。
- `.dockerignore` 排除 `tests/`、`.venv/`、`__pycache__/`。

### 6.2 前端镜像（`frontend/Dockerfile`）

多阶段构建：

```
阶段1 builder: node:22-slim → npm ci → npm run build
阶段2 runtime: nginx:alpine → COPY dist/ + nginx.conf
```

- 构建参数 `VITE_API_BASE` 不需要（同源 `/api`）。
- 运行期只含静态文件与 Nginx，镜像小。

### 6.3 Nginx 配置（`deploy/nginx.conf`）

- `location /` 服务静态文件，SPA 需要 `try_files $uri /index.html`（否则刷新 `/invites` 会 404）。
- `location /api/` 反代到 `backend:8000`。
- **SSE 关键设置**：`proxy_buffering off`、`proxy_read_timeout 300s`、`proxy_http_version 1.1`、`Connection ""`。否则流式回复会变成一次性返回。
- gzip 静态文件。
- 上游用 compose 服务名 `backend`。

## 七、生产 compose（`deploy/docker-compose.yml`）

服务：`nginx`（对外 80）、`backend`、`mysql`、`redis`。

要点：
- **只有 nginx 有 `ports: ["80:80"]`**；backend/mysql/redis 不映射宿主端口。
- `restart: unless-stopped`。
- 内存上限：mysql 512M、backend 512M、redis 128M、nginx 64M（合计 ~1.2G，留余量给系统）。
- MySQL 调优参数（`deploy/mysql/my.cnf`）：
  - `innodb_buffer_pool_size=128M`
  - `innodb_log_file_size=64M`
  - `max_connections=50`
  - `performance_schema=OFF`（省内存）
  - `character-set-server=utf8mb4`
- MySQL 数据用命名卷持久化。
- backend 依赖 mysql（healthy）与 redis。
- 环境变量来自服务器上的 `.env`（`env_file`），不在 compose 里写死密码。
- 健康检查：backend `/api/health`；mysql `mysqladmin ping`。

**注意**：`APP_ORIGIN` 留空即可（同 Host 比对生效）；若要填写，用 `http://<公网IP>` 形式，不带端口。

## 八、数据库迁移

- 新增 `deploy/migrate.sh`：在 backend 镜像里执行 `alembic upgrade head`。
- 部署流程中作为独立步骤：`docker compose run --rm backend alembic upgrade head`，然后 `docker compose up -d`。
- **原因**：后端容器启动时自动迁移会在多副本/重启循环时并发执行迁移，Alembic 可能冲突。独立步骤还能在迁移失败时中止部署。

## 八点五、ACR 与网络（评审补充）

**ACR 版本**：使用**个人版**（免费），不要求企业版。个人版**不支持 VPC 内网端点**，因此 ECS 拉镜像走公网、产生少量流量费用。对本项目（镜像合计约 200MB，部署频率低）可以接受。若将来要省流量再升级企业版并配置内网。

**GitHub Actions runner 网络风险**：GitHub 托管的 runner 在境外，推送镜像到 ACR 华北节点可能慢或偶发失败。处理方式：
- 构建与推送步骤加 `retry`（最多 3 次）
- 若长期不稳定，改用**阿里云 ACR 的镜像构建服务**（控制台里直接关联 GitHub 仓库），或在国内自建 runner。
- 本方案先按 GitHub 托管 runner 写，失败时人工重跑工作流。

**安全组（阿里云控制台，必须由用户在部署前配置）**：

入方向：
| 端口 | 来源 | 用途 |
|---|---|---|
| 22 | 你的 IP（或 0.0.0.0/0） | SSH |
| 80 | 0.0.0.0/0 | 应用访问 |

出方向：默认全放行，需确认能访问：
- `api.deepseek.com:443`（模型调用）
- ACR 实例专属域名 `:443`（拉镜像；形如 `crpi-<id>.cn-beijing.personal.cr.aliyuncs.com`，不是 `registry.cn-beijing.aliyuncs.com`）

**不开放** 3306、6379、8000。

## 九、配置与密钥

**`.env` 的下发方式**：由运维者**手动**从本地 `scp` 到服务器 `/opt/ai-chat/.env`，权限 `chmod 600`。不通过 GitHub Secrets 转写（那会让密钥经过 CI 日志与工作流存储，违反「密钥不进 CI」的原则）。首次部署前完成。

服务器 `/opt/ai-chat/.env`（仅存在于服务器，权限 600）：

```
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://api.deepseek.com
DATABASE_URL=mysql+asyncmy://app:<强密码>@mysql:3306/chat
REDIS_URL=redis://redis:6379/0
APP_ORIGIN=            # 可留空：同 Host 比对已生效；仅在 Host 被代理改写时才需要填
DAILY_LIMIT_FLASH=80
DAILY_LIMIT_PRO=50
DAILY_LIMIT_SEARCH=30
DAILY_INVITE_LIMIT=3
JWT_SECRET=<随机 32+ 字节>
JWT_TTL_SECONDS=604800
ALLOWED_MODELS=deepseek-flash,deepseek-v4-pro
MYSQL_ROOT_PASSWORD=<强密码>
MYSQL_PASSWORD=<强密码>
```

- `JWT_SECRET` 必须换成随机值（现有默认值会启动失败，因为 `< 32` 校验；现有默认正好 32 字节，能启动但不安全）。
- 提供 `.env.production.example`（占位值，入 Git）与实际 `.env`（不入 Git）。

## 十、GitHub Actions（`.github/workflows/deploy.yml`）

```yaml
on:
  workflow_dispatch:
    inputs:
      tag:
        description: "镜像标签（如 v1、v1.1；默认 latest）"
        default: "latest"

jobs:
  build-and-push:
    - 登录 ACR（secrets: ACR_REGISTRY, ACR_USERNAME, ACR_PASSWORD）
    - build & push backend:<tag>  （失败重试最多 3 次）
    - build & push frontend:<tag> （失败重试最多 3 次）
  deploy:
    needs: build-and-push
    - SSH 到 ECS（secrets: ECS_HOST, ECS_USER, ECS_SSH_KEY）
    - cd /opt/ai-chat
    - 把 compose 里的镜像标签改成本次的 <tag>（写入 .env 里的 IMAGE_TAG）
    - docker compose pull
    - docker compose run --rm backend alembic upgrade head
    - docker compose up -d
    - docker image prune -f
```

**标签一致性**（评审指出的问题）：compose 里镜像写成 `${IMAGE_TAG}` 变量，工作流在部署前把 `IMAGE_TAG=<tag>` 写入服务器 `.env`。这样「输入的 tag」与「实际部署的 tag」一致，回滚才有意义。

需要的 GitHub Secrets：
| 名称 | 内容 |
|---|---|
| `ACR_REGISTRY` | 实例专属域名，如 `crpi-js7pol7g4catmfqi.cn-beijing.personal.cr.aliyuncs.com` |
| `ACR_NAMESPACE` | ACR 命名空间 |
| `ACR_USERNAME` / `ACR_PASSWORD` | ACR 访问凭证 |
| `ECS_HOST` | 公网 IP |
| `ECS_USER` | `root` 或部署用户 |
| `ECS_SSH_KEY` | 私钥 |
| `ECS_KNOWNS` | 可选，known_hosts |

## 十一、服务器初始化（一次性）

`deploy/bootstrap.sh`（在 ECS 上执行一次，**必须幂等**：重复执行不报错、不重复安装）：

1. **预检查（失败即停止并打印原因）**：
   - 是否 root 或有 sudo
   - 80 端口是否已被占用（`ss -lntp | grep :80`）
   - 系统是否为 Ubuntu 且 `apt` 可用
2. 安装 Docker Engine + compose plugin —— **先检测 `command -v docker`**，已装则跳过；未装才执行官方 apt 源安装。
3. 创建 2 GiB swap（先检测 `/swapfile` 是否已启用，已启用则跳过），写入 `/etc/fstab`。
   - 同时设 `vm.swappiness=10`（默认 60 在数据库场景下过于激进）
4. 创建 `/opt/ai-chat`，放 `docker-compose.yml`、`nginx.conf`、`my.cnf`。
5. 检查 `/opt/ai-chat/.env` 是否存在；不存在则打印说明后**退出**（`.env` 由运维者手动 scp，脚本不生成密钥）。
6. `docker compose pull && up -d`。
7. 输出访问地址与首次邀请码生成命令。

**部署身份**：使用 `root`。原因：需要操作 Docker、写 `/opt`、改 `/etc/fstab`；再配一个 deploy 用户要处理 docker 组、sudoers、文件权限，对本项目是额外复杂度。安全边界改由 SSH 密钥 + 安全组限制来源 IP 承担。

## 十一之二、首次部署的人工前置步骤

这些**必须由你在阿里云控制台完成**，脚本无法代做：

1. **确认/绑定固定公网 IP**（关键，见第十五节）。
2. **安全组**：入方向开 22（限你的 IP）与 80（0.0.0.0/0）。
3. **创建 ACR 个人版实例**，命名空间 + 两个仓库（backend、frontend），记下访问凭证。
4. **本地准备 `.env` 并 scp 到服务器**。
5. **在 GitHub 仓库配置 6 个 Secrets**。
6. **本地验证 SSH 可用**（`ssh -i <key> root@<ip>`）。

提供一份 `deploy/SETUP-CHECKLIST.md` 把上述步骤写成可勾选清单。

## 十二、测试与验证

- 本地：`docker compose -f deploy/docker-compose.yml build` 成功。
- 本地起一遍生产 compose（用 `docker compose -f deploy/... up`），验证：
  - `http://localhost/` 返回前端页面
  - `http://localhost/api/health` 返回 `{"ok":true}`
  - 注册 → 登录 → 发消息，**流式逐字出现**（这是 Nginx buffering 的关键验证）
  - 刷新 `/invites` 不 404（SPA fallback）
  - `docker compose exec mysql mysql ...` 检查字符集
- 内存：`docker stats` 观察四个容器合计不超 1.3G；并发几条后仍稳定。
- 迁移：`docker compose run --rm backend alembic upgrade head` 可重复执行不报错。

## 十三、回滚

- 镜像标签：每次构建推 `<输入tag>` 与 `<git sha>` 两个标签（sha 标签永远唯一，便于精确回滚）。
- `deploy/rollback.sh <tag-or-sha>`：改写服务器 `.env` 里的 `IMAGE_TAG` → `docker compose pull && up -d`。
- **由你手动 SSH 执行**（不做成 workflow，避免「一键回滚」被误触发）。
- 数据库回滚不在本方案内（迁移只做向前；如需回退表结构则人工处理）。

## 十四、交给构建者的自由

- Dockerfile 的具体层顺序、健康检查写法。
- Nginx 的 gzip 与缓存头细节。
- swap 大小（2G 或 1G）。
- GitHub Actions 的 job 拆分粒度。
- `.env.production.example` 的注释详略。

## 十五、风险与提醒

### 15.1 公网 IP 非固定（已通过同 Host 比对解决）

实测 ECS 的公网 IP **不是固定公网 IP，也不是弹性公网 IP（EIP）** —— 按量实例停机再启动后 IP 可能变化。

**已做的处理**：把 `OriginGuardMiddleware` 改成同 Host 比对（见第三节），`APP_ORIGIN` 留空即可。IP 变化后无需改配置、无需重启，非 GET 请求自动适配。

**仍然存在的风险**：IP 变化后你需要知道**新 IP** 才能访问。建议每次实例重启后在控制台确认一次；如果要彻底省心，随时可以绑 EIP。

**没有采纳的方案**：绑定 EIP（固定 IP）。用户明确表示本项目为练习用途，不为固定 IP 付费；同 Host 比对已解决同一问题。

### 15.2 其他

- **HTTP 明文**：密码与 JWT 走公网明文，仅适合小圈子。加域名与 HTTPS 是后续单独任务。
- **2 GiB 很紧**：MySQL 调优参数与内存上限必须保留，不能删。首次 `docker build` 在服务器上跑会吃内存，所以构建放在 GitHub Actions，服务器只拉镜像。
- **ACR 个人版无内网端点**：拉镜像走公网流量，镜像约 200MB/次。可接受，升级企业版可省。
- **GitHub runner 在境外**：推 ACR 可能慢/失败，已加 retry；长期不稳可换 ACR 构建服务。
- **迁移只向前**：Alembic 迁移回滚需要人工判断，脚本不自动执行 downgrade。
