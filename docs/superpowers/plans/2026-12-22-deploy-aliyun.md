# 阿里云 Docker 部署 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把应用打包成镜像，通过 docker compose 部署到阿里云 ECS，用 GitHub Actions 手工触发构建与部署。

**Architecture:** 单机 docker compose 四服务：`nginx`（对外 80，同时托管前端静态文件与反代 `/api`）、`backend`（uvicorn 8000）、`mysql`、`redis`。只有 nginx 映射宿主端口。GitHub Actions 构建两个镜像推 ACR，SSH 到 ECS 拉镜像、跑迁移、重启。

**Tech Stack:** Docker、docker compose plugin、Nginx、阿里云 ACR、GitHub Actions、MySQL 8.4、Redis 7.4、Python 3.12-slim、Node 22-slim

**Spec:** `docs/superpowers/specs/2026-12-22-deploy-aliyun-design.md`

## Global Constraints

- 服务器：阿里云 ECS 华北2（北京），Ubuntu，2 vCPU / 2 GiB，全新实例。
- 访问：公网 IP + HTTP，无域名无证书。
- `APP_ORIGIN` 必须是 `http://<公网IP>`（无端口号），否则所有非 GET 请求 403。
- **只有 nginx 映射宿主端口 80**；backend / mysql / redis 不映射任何宿主端口。
- 容器内存上限：mysql 512M、backend 512M、redis 128M、nginx 64M。
- MySQL 调优必须包含：`innodb_buffer_pool_size=128M`、`innodb_log_file_size=64M`、`max_connections=50`、`performance_schema=OFF`、`character-set-server=utf8mb4`。
- 后端 uvicorn 用 `--workers 1`。
- 迁移在部署流程中独立执行：`docker compose run --rm backend alembic upgrade head`。
- Nginx SSE 必须：`proxy_buffering off`、`proxy_read_timeout 300s`、`proxy_http_version 1.1`、`Connection ""`。
- Nginx SPA 必须：`try_files $uri /index.html`。
- 密钥不进入 Git 与镜像；`.env` 由运维者手动 scp 到服务器并 `chmod 600`。
- 镜像标签通过 `IMAGE_TAG` 变量注入，compose 里写 `${IMAGE_TAG}`。
- 所有路径以 `/opt/ai-chat` 为服务器部署目录。
- 现有开发用 `docker-compose.yml` 保持不动；生产配置放 `deploy/`。

## Review Focus

以下是这套部署最可能在生产上翻车、但静态检查发现不了的五处：

1. **SSE 被 Nginx 缓冲**：聊天从「逐字出现」变成「等十几秒一次性到达」。用户会以为卡死。验证方式必须是真的 `curl -N` 看分块到达，而不是看最终内容对不对。
2. **刷新 `/invites` 返回 404**：SPA 路由没有 fallback。用户点浏览器刷新就丢失页面。
3. **`APP_ORIGIN` 与实际访问地址不一致**：登录/发消息全部 403，报错只有「请求来源不被允许」。写配置时漏掉协议、多写端口、或用 `localhost` 而非公网 IP 都会触发。
4. **2 GiB 下 MySQL 被 OOM 杀掉**：容器重启但数据卷还在，表面看是「应用突然连不上数据库」。必须用 `docker stats` 实测合计内存，并验证 swap 生效。
5. **迁移失败但 compose 仍然重启**：表结构没更新，后端启动后调用接口报 500。部署脚本必须在迁移失败时中止。

---
## File Structure

| 文件 | 职责 |
|---|---|
| `backend/Dockerfile` | 后端镜像：依赖 + 代码，非 root 运行 |
| `backend/.dockerignore` | 排除 tests/venv/pycache/.env |
| `frontend/Dockerfile` | 前端多阶段：build → nginx:alpine + dist + `deploy/nginx.conf` |
| `.dockerignore`（仓库根） | 缩小前端构建上下文，排除 venv/node_modules/dist/.env |
| `deploy/nginx.conf` | 静态文件 + SPA fallback + `/api` 反代 + SSE 配置 |
| `deploy/docker-compose.yml` | 四服务、内存上限、健康检查、`${IMAGE_TAG}` |
| `deploy/mysql/my.cnf` | MySQL 低内存调优 |
| `deploy/.env.production.example` | 生产变量模板（占位值，入 Git） |
| `deploy/bootstrap.sh` | 服务器一次性初始化（幂等） |
| `deploy/rollback.sh` | 指定标签回滚 |
| `deploy/SETUP-CHECKLIST.md` | 阿里云控制台人工前置清单 |
| `.github/workflows/deploy.yml` | 手工触发的构建 + 部署 |
| `README.md` | 增加部署章节 |

**三处对设计的细化（已复核，理由如下）**

1. **`nginx` 服务直接使用 frontend 镜像**：nginx:alpine + dist + nginx.conf，不额外起独立 nginx 容器。容器数保持四个。
2. **前端镜像的构建上下文是仓库根目录**（`context: .` + `dockerfile: frontend/Dockerfile`），而不是 `./frontend`。原因：`nginx.conf` 的唯一事实来源放在 `deploy/`，构建上下文若限定为 `frontend/` 就无法 COPY 到它，只能复制一份副本 —— 副本会漂移。用根上下文可以直接 `COPY deploy/nginx.conf`，避免两份配置。代价是构建上下文变大，用根目录的 `.dockerignore` 排除 `backend/`、`node_modules/`、`.venv/` 等。
3. **不建 `deploy/migrate.sh`**：设计第八节提到它，但部署流程本身就是 `docker compose run --rm backend alembic upgrade head` 这一条命令，包一层脚本没有独立价值。直接用命令，少一个文件。

---

### Task 1: 后端镜像

**Files:**
- Create: `backend/Dockerfile`, `backend/.dockerignore`

**Interfaces:**
- Produces: 镜像内 `/app` 为工作目录，`app.main:app` 可导入，监听 8000，提供 `GET /api/health`。
- 供 Task 3 的 compose 以 `build: ../backend` 引用。

- [ ] **Step 1: 写 `.dockerignore`**

```
__pycache__/
*.pyc
.pytest_cache/
.venv/
tests/
.env
*.egg-info/
.venv/
```

- [ ] **Step 2: 写 `Dockerfile`**

要点：
- `FROM python:3.12-slim`
- 系统依赖：`gcc` 与 `libffi-dev`（asyncmy / cryptography 的构建期需要）；`curl` 用于健康检查
- 先 `COPY pyproject.toml` 并 `pip install --no-cache-dir .`（只装运行期依赖，不装 `[dev]`），利用缓存层
- 再 `COPY app/ alembic/ alembic.ini`
- 创建非 root 用户 `appuser`，`USER appuser`
- `EXPOSE 8000`
- `HEALTHCHECK` 用 `curl -f http://localhost:8000/api/health`
- `CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--workers","1"]`

- [ ] **Step 3: 构建并验证**

Run:
```bash
cd backend
docker build -t ai-chat-backend:test .
docker run --rm ai-chat-backend:test python -c "from app.main import app; print('import ok')"
```
Expected: 构建成功；打印 `import ok`（证明依赖与代码齐全，无需数据库）。

- [ ] **Step 4: 验证容器内不 non-root、无 .env**

Run:
```bash
docker run --rm ai-chat-backend:test id -u
docker run --rm ai-chat-backend:test ls -a /app | grep -c '\.env$' || echo "no .env"
```
Expected: 非 0 的 uid；`no .env`。

- [ ] **Step 5: 提交**

```bash
git add backend/Dockerfile backend/.dockerignore
git commit -m "feat(阿里云部署):step 1 - 后端镜像"
```

---

### Task 2: 前端镜像与 Nginx 配置

**Files:**
- Create: `frontend/Dockerfile`, `deploy/nginx.conf`, `.dockerignore`（仓库根）

**Interfaces:**
- Consumes: 前端 `npm run build` 产出 `dist/`。
- Produces: 镜像内含 `/usr/share/nginx/html` 静态文件与 `/etc/nginx/conf.d/default.conf`（直接来自 `deploy/nginx.conf`）；监听 80；`/api/` 反代到 `backend:8000`。
- 供 Task 3 / Task 5 以 **根上下文** 构建：`context: .`、`dockerfile: frontend/Dockerfile`。

- [ ] **Step 1: 写仓库根 `.dockerignore`**

排除会让构建上下文膨胀或泄密的内容：

```
backend/.venv/
backend/__pycache__/
backend/tests/
frontend/node_modules/
frontend/dist/
frontend/.env
deploy/.env
.env
.git/
docs/
*.log
```

- [ ] **Step 2: 写 `deploy/nginx.conf`**

必须包含（值为 Global Constraints 里定死的）：
- `listen 80;`
- `root /usr/share/nginx/html;`
- `location / { try_files $uri /index.html; }`
- `location /api/ { proxy_pass http://backend:8000; proxy_buffering off; proxy_read_timeout 300s; proxy_http_version 1.1; proxy_set_header Connection ""; proxy_set_header Host $host; proxy_set_header X-Real-IP $remote_addr; }`
- gzip 对 `text/css application/javascript application/json` 开启
- `/assets/` 路径 `expires 7d`

- [ ] **Step 3: 写 `frontend/Dockerfile`（多阶段，根上下文）**

要点：
- 阶段 1 `FROM node:22-slim AS builder`；`WORKDIR /app`
- `COPY frontend/package.json frontend/package-lock.json ./` → `RUN npm ci`
- `COPY frontend/ ./` → `RUN npm run build`
- 阶段 2 `FROM nginx:alpine`
- `COPY --from=builder /app/dist /usr/share/nginx/html`
- `COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf`
- `EXPOSE 80`

- [ ] **Step 4: 构建并验证静态文件与配置**

Run:
```bash
cd frontend
docker build -f Dockerfile -t ai-chat-frontend:test ..   # 注意：上下文是仓库根
docker run --rm ai-chat-frontend:test ls /usr/share/nginx/html
docker run --rm ai-chat-frontend:test grep -c "proxy_buffering off" /etc/nginx/conf.d/default.conf
```
Expected: 看到 `index.html` 与 `assets/`；`proxy_buffering off` 计数 ≥ 1。

> 本地在仓库根执行更直观：`docker build -f frontend/Dockerfile -t ai-chat-frontend:test .`

- [ ] **Step 5: 提交**

```bash
git add frontend/Dockerfile deploy/nginx.conf .dockerignore
git commit -m "feat(阿里云部署):step 2 - 前端镜像与 nginx 配置"
```

---

### Task 3: 生产 compose 与 MySQL 调优

**Files:**
- Create: `deploy/docker-compose.yml`, `deploy/mysql/my.cnf`, `deploy/.env.production.example`

**Interfaces:**
- Consumes: Task 1 的 backend 镜像、Task 2 的 frontend 镜像。
- Produces: 四个服务 `nginx` / `backend` / `mysql` / `redis`；只暴露 `80`；`docker compose -f deploy/docker-compose.yml up -d` 可起。

- [ ] **Step 1: 写 `deploy/mysql/my.cnf`**

```ini
[mysqld]
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
innodb_buffer_pool_size=128M
innodb_log_file_size=64M
max_connections=50
performance_schema=OFF
key_buffer_size=16M
table_open_cache=64
tmp_table_size=16M
max_heap_table_size=16M
```

- [ ] **Step 2: 写 `deploy/.env.production.example`**

变量与 Spec 第九节逐条一致。`IMAGE_TAG=latest` 额外加一行。所有密钥位置写 `<替换为随机值>`。加注释说明：`APP_ORIGIN` 不含端口号。

- [ ] **Step 3: 写 `deploy/docker-compose.yml`**

**关键决定：只写 `image:`，不写 `build:`。** 服务器上永远只拉镜像，绝不构建（2 GiB 上构建会挤压 MySQL）。本地验证时由 Task 4 的脚本先给镜像打上对应标签，compose 就能找到。

四个服务，每个都写：
- `image: ${ACR_REGISTRY}/${ACR_NAMESPACE}/backend:${IMAGE_TAG}`（nginx 用 `.../frontend:${IMAGE_TAG}`）
- `restart: unless-stopped`
- `env_file: .env`
- `mem_limit`（值见 Global Constraints）
- `healthcheck`

细节：
- `nginx`：`ports: ["80:80"]`，`depends_on: backend`
- `backend`：`expose: ["8000"]`（注意是 `expose` 不是 `ports`），`depends_on: mysql: {condition: service_healthy}, redis`
- `mysql`：`volumes: [mysql_data:/var/lib/mysql, ./mysql/my.cnf:/etc/mysql/conf.d/my.cnf:ro]`，`MYSQL_ROOT_PASSWORD` / `MYSQL_PASSWORD` 从 `.env` 读取，`healthcheck` 用 `mysqladmin ping`
- `redis`：`command: redis-server --maxmemory 96mb --maxmemory-policy allkeys-lru`
- `volumes: mysql_data:`

> `ACR_REGISTRY` / `ACR_NAMESPACE` 也放进 `.env`（服务器上的那份），这样 compose 不需要额外的变量来源。

- [ ] **Step 4: 校验 compose 里前端使用根上下文**

Run: `grep -A2 "frontend" deploy/docker-compose.yml | grep -E "context|dockerfile"`
Expected: 出现 `context: .` 与 `dockerfile: frontend/Dockerfile`。

- [ ] **Step 5: 校验 compose 语法且只有 nginx 有 ports**

Run:
```bash
cd deploy
cp .env.production.example .env
docker compose config > /dev/null && echo "syntax ok"
docker compose config | grep -A2 "ports:" | grep -c "published"
```
Expected: `syntax ok`；`published` 计数为 1（只有 nginx）。
> 校验后删除临时 `.env`：`rm .env`。

- [ ] **Step 6: 提交**

```bash
git add deploy/
git commit -m "feat(阿里云部署):step 3 - 生产 compose 与 mysql 调优"
```

---

### Task 4: 本地端到端验证生产 compose

**Files:**
- Create: `deploy/verify-local.sh`
- 无产品代码改动（验证 Task 1–3 的产物）

**Interfaces:**
- Produces: 一个可在本地重复执行的验证脚本，覆盖 Review Focus 第 1、2、3 条。

- [ ] **Step 1: 准备本地 `.env`**

从 `deploy/.env.production.example` 复制为 `deploy/.env`，改成：
- `ACR_REGISTRY=local`、`ACR_NAMESPACE=ai-chat`、`IMAGE_TAG=latest`（让 compose 的 `image:` 解析成 `local/ai-chat/backend:latest`）
- `APP_ORIGIN=http://localhost`
- `DATABASE_URL=mysql+asyncmy://app:testpass@mysql:3306/chat`
- `REDIS_URL=redis://redis:6379/0`
- `MYSQL_ROOT_PASSWORD=rootpass`、`MYSQL_PASSWORD=testpass`
- 真实 `DEEPSEEK_API_KEY`（SSE 验证需要）
- `JWT_SECRET=` 32 位以上随机串

- [ ] **Step 2: 构建镜像并打上本地标签**

```bash
# 在仓库根目录
docker build -t local/ai-chat/backend:latest ./backend
docker build -f frontend/Dockerfile -t local/ai-chat/frontend:latest .
```

- [ ] **Step 3: 起服务**

Run:
```bash
cd deploy
docker compose up -d
docker compose ps
```
Expected: 四个服务 `Up`，mysql `healthy`。

- [ ] **Step 4: 验证页面与健康检查**

Run:
```bash
curl -s -o /dev/null -w "index:%{http_code}\n" http://localhost/
curl -s http://localhost/api/health
```
Expected: `index:200`；`{"ok":true}`。

- [ ] **Step 5: 验证 SPA fallback（Review Focus 第 2 条）**

Run: `curl -s -o /dev/null -w "invites:%{http_code}\n" http://localhost/invites`
Expected: `invites:200`（不是 404）。

- [ ] **Step 6: 验证 SSE 不被缓冲（Review Focus 第 1 条）**

先注册并建对话，把 ID 记下来：
```bash
# 1) 注册（邀请码通过 docker compose exec backend python -m app.cli create-invite 获取）
curl -s -c cookies.txt -X POST http://localhost/api/auth/register \
  -H "Origin: http://localhost" -H "Content-Type: application/json" \
  -d '{"email":"verify@example.com","password":"password123","display_name":"验证","invite_code":"<生成的码>"}'
# 2) 建对话，记下返回的 id
curl -s -b cookies.txt -X POST http://localhost/api/conversations -H "Origin: http://localhost"
```

再用 `curl -N` 观察**分块到达**（把 `<id>` 换成上一步的对话 ID）：
```bash
curl -sN -b cookies.txt -X POST http://localhost/api/conversations/<id>/messages \
  -H "Origin: http://localhost" -H "Content-Type: application/json" \
  -d '{"content":"请用 100 字介绍异步编程","model":"deepseek-flash","web_search":false}' \
  | while IFS= read -r line; do printf "%s %s\n" "$(date +%S.%N)" "$line"; done | head -20
```
Expected: 各行的时间戳**逐渐递增**（逐块到达）。若所有时间戳几乎相同，说明被缓冲了。

- [ ] **Step 7: 验证 Origin 校验（Review Focus 第 3 条）**

Run: `curl -s -o /dev/null -w "%{http_code}\n" -X POST http://localhost/api/auth/login -H "Origin: http://wrong" -H "Content-Type: application/json" -d '{"email":"a@b.c","password":"12345678"}'`
Expected: `403`。再用正确 Origin 请求 → `401`（进入业务校验）。

- [ ] **Step 8: 实测内存（Review Focus 第 4 条）**

Run: `docker stats --no-stream --format "table {{.Name}}\t{{.MemUsage}}"`
Expected: 四个容器合计 < 1.3 GiB。

- [ ] **Step 9: 验证迁移可重复执行（Review Focus 第 5 条的前提）**

Run: `docker compose run --rm backend alembic upgrade head`
Expected: 首次与再次执行都不报错（第二次输出无新版本或提示已是 head）。

- [ ] **Step 10: 写验证脚本并提交**

把上面 Step 2–9 的命令整理成 `deploy/verify-local.sh`（`set -euo pipefail`，开头注释说明需要真实 `DEEPSEEK_API_KEY` 才能跑 SSE 那一步）。

```bash
docker compose down -v
git add deploy/verify-local.sh
git commit -m "feat(阿里云部署):step 4 - 本地验证脚本"
```

> `.env` 不提交（`.gitignore` 已排除 `.env`）。

---

### Task 5: GitHub Actions 工作流

**Files:**
- Create: `.github/workflows/deploy.yml`

**Interfaces:**
- Consumes: Task 1–3 的 Dockerfile 与 compose。
- Produces: `workflow_dispatch` 触发；输入 `tag`；两个 job `build-and-push` 与 `deploy`。

- [ ] **Step 1: 写工作流**

```yaml
name: deploy
on:
  workflow_dispatch:
    inputs:
      tag:
        description: "镜像标签（默认 latest）"
        default: "latest"

env:
  REGISTRY: ${{ secrets.ACR_REGISTRY }}
  NAMESPACE: ${{ secrets.ACR_NAMESPACE }}

jobs:
  build-and-push:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Login ACR
        uses: docker/login-action@v3
        with:
          registry: ${{ env.REGISTRY }}
          username: ${{ secrets.ACR_USERNAME }}
          password: ${{ secrets.ACR_PASSWORD }}
      - name: Build & push backend
        uses: docker/build-push-action@v6
        with:
          context: ./backend
          push: true
          tags: |
            ${{ env.REGISTRY }}/${{ env.NAMESPACE }}/backend:${{ inputs.tag }}
            ${{ env.REGISTRY }}/${{ env.NAMESPACE }}/backend:${{ github.sha }}
      - name: Build & push frontend
        uses: docker/build-push-action@v6
        with:
          context: .
          file: ./frontend/Dockerfile
          push: true
          tags: |
            ${{ env.REGISTRY }}/${{ env.NAMESPACE }}/frontend:${{ inputs.tag }}
            ${{ env.REGISTRY }}/${{ env.NAMESPACE }}/frontend:${{ github.sha }}

  deploy:
    needs: build-and-push
    runs-on: ubuntu-latest
    steps:
      - name: SSH deploy
        uses: appleboy/ssh-action@v1
        with:
          host: ${{ secrets.ECS_HOST }}
          username: ${{ secrets.ECS_USER }}
          key: ${{ secrets.ECS_SSH_KEY }}
          script: |
            set -e
            cd /opt/ai-chat
            sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=${{ inputs.tag }}/" .env || echo "IMAGE_TAG=${{ inputs.tag }}" >> .env
            docker compose pull
            docker compose run --rm backend alembic upgrade head
            docker compose up -d
            docker image prune -f
```

- [ ] **Step 2: 校验 YAML 语法**

Run: `python -c "import yaml,sys; yaml.safe_load(open('.github/workflows/deploy.yml')); print('yaml ok')"`
Expected: `yaml ok`。

- [ ] **Step 3: 校验关键约束**

Run:
```bash
grep -c "alembic upgrade head" .github/workflows/deploy.yml
grep -c "set -e" .github/workflows/deploy.yml
grep -c "docker compose up -d" .github/workflows/deploy.yml
```
Expected: 各 ≥ 1。`set -e` 保证迁移失败时脚本中止（Review Focus 第 5 条）。

- [ ] **Step 4: 提交**

```bash
git add .github/workflows/deploy.yml
git commit -m "feat(阿里云部署):step 5 - GitHub Actions 工作流"
```

---

### Task 6: 服务器初始化与回滚脚本

**Files:**
- Create: `deploy/bootstrap.sh`, `deploy/rollback.sh`, `deploy/SETUP-CHECKLIST.md`

**Interfaces:**
- Produces: `bootstrap.sh` 幂等可重跑；`rollback.sh <tag>` 切标签并重启。

- [ ] **Step 1: 写 `bootstrap.sh`**

结构（每段先检测再执行）：
1. `set -euo pipefail`
2. 检查 root（`[ "$(id -u)" -eq 0 ] || { echo "需要 root"; exit 1; }`）
3. 检查 Ubuntu（`grep -qi ubuntu /etc/os-release || exit 1`）
4. 检查 80 端口：`ss -lntp | grep -q ':80 ' && { echo "80 被占用"; ss -lntp | grep ':80 '; exit 1; }`
5. Docker：`command -v docker >/dev/null || (apt-get update && apt-get install -y ca-certificates curl gnupg && 官方源 && apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin)`
6. swap：`swapon --show | grep -q /swapfile || (fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile && grep -qx '/swapfile none swap sw 0 0' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab)`；再 `sysctl -w vm.swappiness=10` 并写入 `/etc/sysctl.conf`
7. 检查 `/opt/ai-chat/.env` 存在，不存在则打印说明并 `exit 1`
8. `cd /opt/ai-chat && docker compose pull && docker compose up -d`
9. 等待并打印 `docker compose ps`、访问地址、生成邀请码命令

- [ ] **Step 2: 写 `rollback.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail
TAG="${1:?用法: ./rollback.sh <tag-or-sha>}"
cd /opt/ai-chat
sed -i "s/^IMAGE_TAG=.*/IMAGE_TAG=${TAG}/" .env
docker compose pull
docker compose up -d
docker compose ps
echo "已回滚到 ${TAG}"
```

- [ ] **Step 3: 写 `SETUP-CHECKLIST.md`**

可勾选清单，覆盖 Spec 十一之二 的六项，每项写清「在哪个控制台页面操作、要填什么值」。包含 `APP_ORIGIN` 的写法示例（`http://1.2.3.4`，不带端口）。

- [ ] **Step 4: 校验脚本语法**

Run:
```bash
bash -n deploy/bootstrap.sh && echo "bootstrap ok"
bash -n deploy/rollback.sh && echo "rollback ok"
```
Expected: 两行 ok。

- [ ] **Step 5: 校验幂等检测存在**

Run:
```bash
grep -c "command -v docker" deploy/bootstrap.sh
grep -c "swapon --show" deploy/bootstrap.sh
grep -c "ss -lntp" deploy/bootstrap.sh
```
Expected: 各 ≥ 1。

- [ ] **Step 6: 提交**

```bash
git add deploy/bootstrap.sh deploy/rollback.sh deploy/SETUP-CHECKLIST.md
git commit -m "feat(阿里云部署):step 6 - 服务器初始化与回滚脚本"
```

---

### Task 7: 文档与部署说明

**Files:**
- Modify: `README.md`

**Interfaces:**
- 无新接口。

- [ ] **Step 1: 在 README 新增「部署到阿里云」章节**

内容要点：
- 前置：`deploy/SETUP-CHECKLIST.md` 六项
- 首次部署：scp `deploy/` 到 `/opt/ai-chat/`，`bash bootstrap.sh`
- 日常部署：GitHub 页面 Run workflow，输入 tag
- 回滚：`ssh root@<ip> 'cd /opt/ai-chat && ./rollback.sh <tag>'`
- 排查：`docker compose logs -f backend`、`docker stats`
- 明确写出 HTTP 明文的风险，以及换成域名+HTTPS 是后续任务

- [ ] **Step 2: 校验 README 覆盖关键命令**

Run:
```bash
grep -c "bootstrap.sh" README.md
grep -c "rollback.sh" README.md
grep -c "SETUP-CHECKLIST" README.md
```
Expected: 各 ≥ 1。

- [ ] **Step 3: 提交**

```bash
git add README.md
git commit -m "docs(阿里云部署):step 7 - README 部署章节"
```

---

## 完成标准

- `docker build` 两个镜像均成功。
- 本地 `docker compose -f deploy/docker-compose.yml up -d` 四个服务健康。
- 本地验证：`/` 200、`/invites` 200、`/api/health` 200、SSE 分块到达、错误 Origin 403、内存合计 < 1.3G、迁移可重复执行。
- 工作流 YAML 合法，含 `set -e` 与迁移步骤。
- `bootstrap.sh` / `rollback.sh` 语法合法且含幂等检测。
- README 含部署与回滚命令。

## 交给构建者的自由

- Dockerfile 层顺序与健康检查的具体写法。
- nginx gzip 级别、静态资源缓存时长。
- swap 用 1G 还是 2G。
- GitHub Actions 的 action 版本选择（保持主流版本即可）。
- `SETUP-CHECKLIST.md` 的详略程度。
