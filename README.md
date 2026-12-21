# 多用户 AI 对话应用

一个邀请制、多用户的 AI 对话产品：注册登录、对话历史、DeepSeek 流式回复、模型切换、联网搜索、每日额度。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vite + React 19 + TypeScript + Tailwind CSS v4 + axios + react-markdown |
| 后端 | FastAPI + SQLAlchemy 2.0 (async) + Alembic + Pydantic v2 |
| 数据 | MySQL 8（用户、对话、消息、用量）、Redis（每日额度、防抖） |
| 模型 | DeepSeek API（`deepseek-flash` / `deepseek-v4-pro`，含联网工具） |

前后端分离。开发期用 Vite 代理把 `/api` 转到 8000 端口，因此同源、不启用 CORS。

## 前置依赖

- Docker Desktop（跑 MySQL 与 Redis）
- Python 3.11+
- Node.js 20+

## 首次启动

### 1. 基础设施

```bash
docker compose up -d
docker compose ps          # 等 mysql 变 healthy
```

### 2. 后端

```bash
cd backend
python -m venv .venv
. .venv/Scripts/activate      # Windows bash
pip install -e ".[dev]"

cp ../.env.example .env       # 然后编辑 .env，填入真实 DEEPSEEK_API_KEY
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

确认：`curl http://localhost:8000/api/health` 返回 `{"ok":true}`。

### 3. 前端

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```

### 4. 生成第一个邀请码

应用是邀请制，没有邀请码无法注册。

```bash
cd backend
. .venv/Scripts/activate
python -m app.cli create-invite --note "给自己"
```

把打印出的 12 位邀请码填到注册页即可。

## 管理命令

```bash
cd backend && . .venv/Scripts/activate

python -m app.cli create-invite --note "给小王" --count 3   # 生成管理员邀请码
python -m app.cli list-invites                              # 列出所有码（含生成者）
python -m app.cli list-invites --mine                       # 只列用户自助生成的码
python -m app.cli usage-report --day 2026-12-21             # 某天的用量与成本
python -m app.cli usage-report --from 2026-12-01 --to 2026-12-31
```

## 测试

```bash
# 后端（需要 chat_test 库，见下）
cd backend && . .venv/Scripts/activate && pytest

# 前端
cd frontend && npm test
cd frontend && npm run build
```

测试库准备（只需一次）：

```bash
docker compose exec mysql mysql -uroot -proot -e \
  "CREATE DATABASE IF NOT EXISTS chat_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

## 额度规则

每人每天（北京时间自然日）三本独立账：

| 账本 | 触发 | 上限 |
|---|---|---|
| Flash | 用 `deepseek-flash` 发一条消息 | 80 |
| V4-Pro | 用 `deepseek-v4-pro` 发一条消息 | 50 |
| 联网 | 这条消息开启联网搜索 | 30 |

互不抵扣：开了联网的 v4-pro 消息同时扣 `pro` 与 `search`。上限在 `.env` 里可调（`DAILY_LIMIT_FLASH/PRO/SEARCH`）。

另外有 1 秒发送防抖（前端禁用 + 后端 Redis 锁），防重复提交。

## 邀请码规则

- 管理员用 CLI 生成，不限数量
- 已登录用户可在网页自助生成，每人每天 3 个（`DAILY_INVITE_LIMIT`）
- 每个码只能使用一次

## 常见问题

**聊天的回复不是流式的（一次性出现）**
Nginx 反代默认缓冲响应。需关闭 buffering：`proxy_buffering off`，并拉长 `proxy_read_timeout`（如 300s）。后端已发送 `X-Accel-Buffering: no`，但 Nginx 仍可能忽略。

**请求返回 401**
后端比对请求的 `Origin` 主机与 `Host` 是否一致。若访问地址与反向代理配置不一致（例如代理改写了 `Host`），需要把 `APP_ORIGIN` 显式设为实际访问地址。

**返回 429，但不知道是哪种**
响应体带 `reason` 字段：`"quota"` 是额度耗尽，`"debounce"` 是 1 秒内重复发送。前端已分别处理。

**注册时提示「邀请码无效或已被使用」**
每个码只能用一次。用 `python -m app.cli list-invites` 看哪些还没用。

**数据库连接报 `Public key retrieval is not allowed`**
MySQL 8.4 默认 `caching_sha2_password`。代码已设置 `allow_public_key_retrieval=True`，还需要 `cryptography` 包（已在依赖里）。若仍失败，确认 `.env` 的 `DATABASE_URL` 使用 `mysql+asyncmy://`。

**测试卡住不动**
可能是上一次被中断的 pytest 进程残留连接、持有 metadata lock。处理：

```bash
docker compose exec mysql bash -c "mysql -uroot -proot -sN -e \"SELECT id FROM information_schema.processlist WHERE db='chat_test'\" | while read id; do mysql -uroot -proot -e \"KILL \$id\"; done"
docker compose exec mysql mysql -uroot -proot -e "DROP DATABASE chat_test; CREATE DATABASE chat_test CHARACTER SET utf8mb4;"
```

## 部署到阿里云 ECS

把应用部署到一台公网 ECS，`docker compose` 跑四个容器（nginx / backend / mysql / redis），GitHub Actions 手工触发构建与部署。

> **访问方式是公网 IP + HTTP，没有域名和证书**：密码与登录态走公网明文，适合小圈子自用。换成域名 + HTTPS 是后续任务。

### 一次性准备

按 `deploy/SETUP-CHECKLIST.md` 逐项完成（记下公网 IP、开安全组 22/80、建 ACR、准备 `.env`、配 GitHub Secrets、验证 SSH）。

**`APP_ORIGIN` 留空即可**：Origin 守卫默认比对「Origin 主机 == 请求 Host」，公网 IP 变化（按量实例重启）或以后换域名都自动适配。只有在前面挂了会改写 `Host` 的代理/CDN 时，才需要把它显式设为实际访问地址。

### 首次部署

```bash
# 1. 上传部署文件
scp -r deploy/docker-compose.yml deploy/bootstrap.sh deploy/rollback.sh deploy/mysql \
  root@<公网IP>:/opt/ai-chat/
scp deploy/.env root@<公网IP>:/opt/ai-chat/.env
ssh root@<公网IP> 'chmod 600 /opt/ai-chat/.env'

# 2. 在 GitHub 构建并推送镜像
#    合并 PR 到 main 会自动触发；也可在 Actions 页面手工 Run workflow

# 3. 在服务器初始化
ssh root@<公网IP> 'cd /opt/ai-chat && bash bootstrap.sh'
```

`bootstrap.sh` 幂等，重复执行不会重复安装。它会：装 Docker、建 2G swap、拉镜像、启动、等待就绪。

### 日常部署：三条触发路径

| 触发 | 做什么 | 是否上线 |
|---|---|---|
| **PR 到 main** | 构建前后端镜像 + 跑后端/前端测试（MySQL、Redis 由 CI 临时启动） | **否**，只验证 |
| **push 到 main**（合并 PR） | 构建 → 推 ACR → SSH 部署 | **是** |
| **手工 Run workflow** | 同 push main，可指定标签 | 是 |

PR 只验证不部署，因为 PR 里的代码尚未合并，上线它等于让生产跑未批准的代码。

**代价**：每次合并到 main 都会重启生产容器，正在进行的聊天连接中断约 10–20 秒。若这个不可接受，需要给后端加优雅重启（当前未做）。

流程细节：构建镜像并推 ACR → SSH 改写服务器 `.env` 的 `IMAGE_TAG` → `docker compose pull` → `alembic upgrade head` → `up -d`。

迁移失败时脚本以 `set -e` 中止，不会带着旧表结构重启。

### 回滚

```bash
ssh root@<公网IP> 'cd /opt/ai-chat && bash rollback.sh <之前的标签或 sha>'
```

每次构建都会推两个标签：输入的 `tag` 与 `git sha`。用 sha 可以精确回到某次构建。

### 排查

```bash
# 服务状态与资源
ssh root@<公网IP> 'cd /opt/ai-chat && docker compose ps && docker stats --no-stream'

# 后端日志
ssh root@<公网IP> 'cd /opt/ai-chat && docker compose logs -f backend'

# 数据库
ssh root@<公网IP> 'cd /opt/ai-chat && docker compose exec mysql mysql -uroot -p"$MYSQL_ROOT_PASSWORD" chat'
```

**流式回复变成一次性返回** → 检查 `deploy/nginx.conf` 里的 `proxy_buffering off` 与 `proxy_read_timeout 300s` 是否还在。

**所有操作返回 403** → 请求的 `Origin` 主机与后端看到的 `Host` 不一致。若前面有代理改写了 `Host`，把 `APP_ORIGIN` 设为实际访问地址即可。

**MySQL 反复重启** → 2 GiB 内存被挤爆。检查 `deploy/mysql/my.cnf` 的调优参数与 compose 里的 `mem_limit` 是否被改过，以及 `swapon --show` 是否有 swap。

## 文档

- 开发规范：`CLAUDE.md`
- 设计与计划：`docs/superpowers/`
- 手动验收清单：`docs/manual-acceptance.md`
- 部署前置清单：`deploy/SETUP-CHECKLIST.md`

## 项目结构

```
backend/            FastAPI 应用
  app/
    routers/        auth / conversations / chat / quota / invites
    services/       auth / invites / quota / llm
    models.py       五张表
    cli.py          管理命令
  alembic/          迁移
  tests/            pytest
frontend/           Vite + React
  src/
    api/            axios 封装 + 各接口模块（chat 走 fetch 流）
    components/     侧栏、额度、消息气泡、输入区
    hooks/          useChat（流式状态、停止、防抖）
    lib/            SSE 解析、模型常量
    pages/          登录、注册、聊天、邀请码
docs/
  superpowers/      specs 与 plans
  manual-acceptance.md
```
