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
检查 `.env` 的 `APP_ORIGIN` 是否与浏览器实际地址一致（默认 `http://localhost:5173`）。cookie 是 `HttpOnly` 且校验 Origin，两者不一致会被 403/401 拦下。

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

## 文档

- 开发规范：`CLAUDE.md`
- 设计与计划：`docs/superpowers/`
- 手动验收清单：`docs/manual-acceptance.md`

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
