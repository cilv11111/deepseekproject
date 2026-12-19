# 多用户 AI 对话应用 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 交付一个可运行的多用户 AI 对话产品：邀请码注册、JWT 登录、对话持久化、DeepSeek 流式回复、模型切换、联网搜索、三本每日额度、停止生成与防抖。

**Architecture:** 前后端分离。`backend/` 是 FastAPI + MySQL(SQLAlchemy async / asyncmy) + Redis(额度与防抖)，负责一切规则与模型调用；`frontend/` 是 Vite + React + TS，普通接口走 axios，SSE 走 fetch + ReadableStream。开发期 Vite 代理 `/api` 到 8000 端口，生产由 Nginx 同域反代，故两端均不启用 CORS。

**Tech Stack:** Python 3.11+ / FastAPI / SQLAlchemy 2.0 async / asyncmy / Alembic / Pydantic v2 / PyJWT / argon2-cffi / redis.asyncio / openai SDK (base_url=DeepSeek) / pytest。TypeScript / React 18 / Vite / React Router 6 / axios / Tailwind v4 / react-markdown / Vitest。

**Prerequisite:** Task 1 额外需要 `pymysql`（Alembic 跑同步迁移用）。`pip install pymysql`。

**Spec:** `docs/superpowers/specs/2026-12-19-ai-chat-app-design.md`（总览，冲突时以此为准）+ `2026-12-19-ai-chat-backend-design.md` + `2026-12-19-ai-chat-frontend-design.md`

## Global Constraints

- 技术栈固定：前端 TypeScript；后端 FastAPI + MySQL + Redis；前后端分离。不得替换。
- 表定义、字段名、接口路径、JSON 形状以 `2026-12-19-ai-chat-backend-design.md` 为准，本计划的签名与之逐字一致。
- 额度上限：`flash=80`、`pro=50`、`search=30`（每日，Asia/Shanghai），配置项 `DAILY_LIMIT_FLASH/PRO/SEARCH`。
- 邀请码自助生成：每人每天 3 个（`DAILY_INVITE_LIMIT=3`）。
- 同用户发消息最小间隔 1000ms（Redis `SET NX PX 1000`）。
- JWT：HS256，`sub=str(user_id)`，7 天；cookie `access_token`，`HttpOnly; SameSite=Lax; Path=/`，生产加 `Secure`。
- 429 响应体固定含 `reason`：`"quota"` 或 `"debounce"`。
- 所有会话接口对非本人资源返回 **404**（不是 403）。
- 上下文取最近 **20** 条消息；单条消息 `content` 上限 **8000** 字符。
- DeepSeek 调用固定 `thinking={"type":"disabled"}`、`stream=True`、`stream_options={"include_usage": True}`；模型白名单 `deepseek-flash` / `deepseek-v4-pro`。
- 前端普通请求用 axios（`withCredentials: true`）；SSE 必须用 `fetch` + `ReadableStream`，不得改用 axios。
- 中文界面与中文错误文案；错误统一 `{"detail": "..."}`。
- 任何密钥不得进入前端代码或响应体。

## Review Focus

以下五类是设计文档隐含、但容易被实现者忽略的输入/故障，本计划在每个归属任务里都配了对应测试：

1. **用户在上一条流未结束前再次发送**（或连点、回车连发）：应被 1 秒防抖与前端禁用挡住，不得产生两条并发上游请求或重复扣额度。
2. **用户中途点「停止生成」**：后端必须停止读上游、已收内容入库且 `is_complete=0`，并仍记一条 `usage_events`；不得因 `CancelledError` 被吞而继续消耗 API。
3. **配额边界与跨日**：第 81/51/31 次请求必须 429；跨北京时间 00:00 必须归零；`pro+联网` 同时超限时另一本不得被扣。
4. **他人资源与失效凭证**：改 URL 的 id、篡改签名 JWT、过期 JWT 都必须拒绝（404 / 401），且不能泄露资源是否存在。
5. **空内容、超长内容、全空白内容**：必须被拒绝且不落库、不扣额度。

另需在 Task 6 的测试中固定如下边界行为（设计已定，实现者最容易漏）：
- 用户消息 `content` 原样存库（只 `strip()` 后判空，不存 trimmed 版本以外的改写）。
- title 截断只对首条用户消息执行，且写成 `content[:30]`。
- 空内容返回 422 而非 400（沿用 Pydantic 校验风格）。

---

## Phase 0：仓库与依赖（Task 0）

### Task 0: 初始化仓库与基础文件

**Files:**
- Create: `.gitignore`, `README.md`, `docker-compose.yml`, `.env.example`

**Interfaces:**
- Produces: 供后续所有任务使用的 MySQL/Redis 本地实例与仓库结构。

- [ ] **Step 1: 初始化 git**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
git init
```

- [ ] **Step 2: 写 `.gitignore`**

内容需覆盖 `node_modules/`、`dist/`、`__pycache__/`、`.venv/`、`.env`、`*.pyc`、`.pytest_cache/`。

- [ ] **Step 3: 写 `docker-compose.yml`（开发用 mysql + redis）**

```yaml
services:
  mysql:
    image: mysql:8.4
    environment:
      MYSQL_DATABASE: chat
      MYSQL_USER: app
      MYSQL_PASSWORD: app
      MYSQL_ROOT_PASSWORD: root
    command: --character-set-server=utf8mb4 --collation-server=utf8mb4_unicode_ci
    ports: ["3306:3306"]
    volumes: ["mysql_data:/var/lib/mysql"]
    healthcheck:
      test: ["CMD", "mysqladmin", "ping", "-h", "localhost", "-uroot", "-proot"]
      interval: 5s
      timeout: 5s
      retries: 20
  redis:
    image: redis:7.4
    ports: ["6379:6379"]
volumes:
  mysql_data:
```

- [ ] **Step 4: 写 `.env.example`**

```
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DATABASE_URL=mysql+asyncmy://app:app@localhost:3306/chat
TEST_DATABASE_URL=mysql+asyncmy://root:root@localhost:3306/chat_test
REDIS_URL=redis://localhost:6379/0
APP_ORIGIN=http://localhost:5173
DAILY_LIMIT_FLASH=80
DAILY_LIMIT_PRO=50
DAILY_LIMIT_SEARCH=30
DAILY_INVITE_LIMIT=3
JWT_SECRET=change-me-in-production-32-bytes
JWT_TTL_SECONDS=604800
ALLOWED_MODELS=deepseek-flash,deepseek-v4-pro
```

- [ ] **Step 5: 起服务并验证**

Run: `docker compose up -d && docker compose ps`
Expected: mysql 与 redis 均为 `running`（mysql 为 healthy）。

- [ ] **Step 6: Commit**

```bash
git add .gitignore README.md docker-compose.yml .env.example
git commit -m "chore: init repo, compose and env template"
```

---

## Phase 1：后端

### Task 1: 后端骨架、配置、数据库与迁移

**Files:**
- Create: `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/app/models.py`, `backend/app/main.py`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`
- Test: `backend/tests/conftest.py`, `backend/tests/test_models.py`

**Interfaces:**
- Produces:
  - `app.config.Settings`（字段与 `.env.example` 同名，`settings` 单例）
  - `app.db.Base`（`DeclarativeBase`）、`app.db.engine`、`app.db.SessionLocal`（`async_sessionmaker`）、`async def get_session() -> AsyncIterator[AsyncSession]`
  - `app.models.User / InviteCode / Conversation / Message / UsageEvent`
  - `app.main.app`（FastAPI 实例，含 `GET /api/health` 返回 `{"ok": true}`）

- [ ] **Step 1: 建目录与 pyproject**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
mkdir -p backend/app/{routers,services} backend/tests backend/alembic/versions
cd backend && python -m venv .venv && . .venv/Scripts/activate
```

`pyproject.toml` 依赖：`fastapi`、`uvicorn[standard]`、`sqlalchemy[asyncio]`、`asyncmy`、`pymysql`（Alembic 同步迁移）、`alembic`、`pydantic-settings`、`pyjwt`、`argon2-cffi`、`redis`、`openai`、`httpx`；dev 依赖：`pytest`、`pytest-asyncio`、`anyio`。

- [ ] **Step 2: 写配置 `app/config.py`**

`Settings(BaseSettings)` 字段：`deepseek_api_key`、`deepseek_base_url`、`database_url`、`test_database_url`、`redis_url`、`app_origin`、`daily_limit_flash`、`daily_limit_pro`、`daily_limit_search`、`daily_invite_limit`、`jwt_secret`、`jwt_ttl_seconds`、`allowed_models`（逗号分隔字符串，提供 `allowed_models_list` 属性）。`model_config = SettingsConfigDict(env_file=".env", extra="ignore")`。

在校验器中：`len(jwt_secret) < 32` 抛出启动错误（文案 `JWT_SECRET 必须至少 32 字节`）。

- [ ] **Step 3: 写 `app/db.py`**

`engine = create_async_engine(settings.database_url, pool_pre_ping=True)`；`SessionLocal = async_sessionmaker(engine, expire_on_commit=False)`；`get_session()` 依赖里 `async with SessionLocal() as s: yield s`。

- [ ] **Step 4: 写 `app/models.py`（字段逐字对齐后端设计第五节）**

- `users`: id BIGINT PK autoincrement, email VARCHAR(255) unique, password_hash VARCHAR(255), display_name VARCHAR(60), created_at DateTime
- `invite_codes`: code VARCHAR(32) PK, note VARCHAR(100) nullable, created_by BIGINT FK users.id nullable, used_by BIGINT FK users.id nullable, used_at nullable, created_at
- `conversations`: id, user_id FK not null, title VARCHAR(100), created_at, updated_at；`Index("ix_conv_user_updated", "user_id", "updated_at")`
- `messages`: id, conversation_id FK (ondelete cascade), role Enum('user','assistant'), content Text, model VARCHAR(40) nullable, web_search Boolean default False, token_count Integer nullable, is_complete Boolean default True, created_at；`Index("ix_msg_conv_id", "conversation_id", "id")`
- `usage_events`: id, user_id FK, day Date, model VARCHAR(40), prompt_tokens Integer nullable, completion_tokens Integer nullable, search_count Integer default 0, created_at；`Index("ix_usage_user_day", "user_id", "day")`

文本列用 `Text`（MySQL 映射为 TEXT），`created_at` 默认 `datetime.now(timezone.utc)`。

- [ ] **Step 5: 写 Alembic 初始迁移**

`alembic init alembic` 后改 `env.py`：从 `app.config.settings.database_url` 读 URL，`target_metadata = Base.metadata`，`run_migrations_online` 用同步风格的 `engine_from_config` 配 `mysql+asyncmy` 对应的 sync 驱动（`mysql+pymysql`）或在 `env.py` 里用 `async_engine_from_config`。生成并手写 `0001_initial.py`，内容与 `models.py` 逐表一致。

- [ ] **Step 6: 写 `app/main.py`（只挂 health 路由）**

```python
app = FastAPI(title="AI Chat API")
@app.get("/api/health")
async def health() -> dict: return {"ok": True}
```

- [ ] **Step 7: 写测试夹具 `tests/conftest.py`**

要点：读取 `TEST_DATABASE_URL`；session 级 fixture 创建所有表（`Base.metadata.create_all`），结束后 `drop_all`；function 级 fixture 在每个测试前清空所有表；`redis` fixture 用 `settings.redis_url` 并 `flushdb`；`app_override` fixture 用 `app.dependency_overrides[get_session]` 注入测试 session factory。

- [ ] **Step 8: 写测试 `tests/test_models.py`**

断言：插入 user 后查询得到同一 email；删除 conversation 后其 messages 被级联删除（用 `await session.delete(conv)` 后 `select count`）。

- [ ] **Step 9: 运行**

```bash
pytest tests/test_models.py -v
```
Expected: PASS。若 Alembic 未跑，先 `alembic upgrade head` 建正式库表。

- [ ] **Step 10: Commit**

```bash
git add backend
git commit -m "feat(backend): scaffold, config, models and initial migration"
```

---

### Task 2: 邀请码服务（管理员与自助生成共用）

**Files:**
- Create: `backend/app/services/invites.py`
- Test: `backend/tests/test_invites.py`

**Interfaces:**
- Consumes: `app.models.InviteCode`
- Produces:
  - `async def generate_code(session: AsyncSession, created_by: int | None, note: str | None = None) -> InviteCode`
  - `async def consume_code(session: AsyncSession, code: str) -> InviteCode`（不存在或已用 → `ValueError("邀请码无效或已被使用")`）
  - `async def count_today_by_creator(session: AsyncSession, user_id: int, now_utc: datetime) -> int`
  - `CODE_ALPHABET`（去掉易混字符 O/0/I/1 的大写字母数字）

- [ ] **Step 1: 写失败测试**

```python
async def test_consume_code_twice_fails(session):
    code = await generate_code(session, None, "给小王")
    await session.commit()
    await consume_code(session, code.code)
    await session.commit()
    with pytest.raises(ValueError, match="已被使用"):
        await consume_code(session, code.code)

async def test_count_today_excludes_yesterday(session):
    # 直接插入 created_at = now - 1 day 的码，断言计数为 0
```

- [ ] **Step 2: 运行，确认失败**（`pytest tests/test_invites.py -v`，ImportError 或 AttributeError）

- [ ] **Step 3: 实现**

`generate_code` 生成 12 位（用 `secrets.choice(CODE_ALPHABET)`），冲突重试最多 5 次。`consume_code` 用 `select(InviteCode).where(code=...).with_for_update()`。`count_today_by_creator` 以北京时间当日 00:00 换算成 UTC 作下界。

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/invites.py backend/tests/test_invites.py
git commit -m "feat(backend): invite code service"
```

---

### Task 3: 认证（JWT + argon2）与 auth 路由

**Files:**
- Create: `backend/app/services/auth.py`, `backend/app/schemas.py`, `backend/app/deps.py`, `backend/app/routers/__init__.py`, `backend/app/routers/auth.py`, `backend/app/middleware.py`
- Modify: `backend/app/main.py`（注册路由与 Origin 中间件）
- Test: `backend/tests/test_auth.py`, `backend/tests/test_origin.py`

**Interfaces:**
- Consumes: `services.invites.generate_code/consume_code`（本任务只消费 `consume_code`）
- Produces:
  - `services/auth.py`: `hash_password(str) -> str`、`verify_password(str, str) -> bool`、`create_access_token(user_id: int) -> tuple[str, datetime]`、`decode_access_token(str) -> int`（失败抛 `InvalidTokenError`）
  - `deps.py`: `get_current_user(session, request) -> User`（失败 401 `{"detail":"请先登录"}`）
  - `schemas.py`: `RegisterIn`, `LoginIn`, `UserOut`
  - `routers/auth.py`: `POST /api/auth/register`、`POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`
  - `middleware.py`: `OriginGuardMiddleware`

- [ ] **Step 1: 写失败测试 `test_auth.py`（含 Review Focus 2、3、4 的对应项）**

覆盖：重复邮箱注册 → 400；无效/已用邀请码 → 400；正常注册后 cookie 含 `access_token` 且 `HttpOnly`；错误密码与不存在邮箱返回同一文案「邮箱或密码不正确」且均 401；未带 cookie 访问 `/api/auth/me` → 401；篡改签名的 token → 401；过期 token（构造 `exp` 为过去）→ 401；注册成功后可直接访问 `/api/auth/me`。

- [ ] **Step 2: 写失败测试 `test_origin.py`**

`POST /api/auth/login` 缺 `Origin` → 403；`Origin: http://evil.example` → 403；`Origin: {APP_ORIGIN}` → 正常进入业务校验。`GET /api/health` 无 Origin 仍 200。

- [ ] **Step 3: 运行确认失败**

- [ ] **Step 4: 实现**

- 密码：`argon2.PasswordHasher()`，`hash`/`verify` 包一层。
- JWT：`jwt.encode({"sub": str(user_id), "iat": now, "exp": now + ttl, "jti": secrets.token_hex(8)}, secret, algorithm="HS256")`；解码 `jwt.decode(token, secret, algorithms=["HS256"])`。
- 注册：邮箱 `strip().lower()`；密码长度 >= 8；同一事务内 `consume_code` → 建 User → commit；成功后 `create_access_token` 并 `set_cookie`（`key="access_token"`，`httponly=True`，`samesite="lax"`，`max_age=ttl`）。
- 登录：查邮箱，不存在或 `verify_password` 失败 → 401 同文案。
- 登出：`delete_cookie("access_token")`。
- `OriginGuardMiddleware`（`BaseHTTPMiddleware`）：`request.method not in ("GET","HEAD","OPTIONS")` 时要求 `Origin` 头等于 `settings.app_origin`，否则 403。

- [ ] **Step 5: 运行通过**

- [ ] **Step 6: 提交**

```bash
git add backend/app backend/tests
git commit -m "feat(backend): auth with JWT cookie, origin guard"
```

---

### Task 4: 额度服务（Redis Lua 原子扣减）

**Files:**
- Create: `backend/app/services/quota.py`, `backend/app/routers/quota.py`
- Modify: `backend/app/main.py`（挂载路由）
- Test: `backend/tests/test_quota.py`

**Interfaces:**
- Produces:
  - `class QuotaResult(NamedTuple): ok: bool; exhausted: str | None; snapshot: dict[str, dict[str, int]]`
  - `async def consume(redis, user_id: int, model: str, web_search: bool, now_utc: datetime) -> QuotaResult`
  - `async def snapshot(redis, user_id: int, now_utc: datetime) -> dict[str, dict[str, int]]`
  - `GET /api/quota` 返回 `{"flash": {...}, "pro": {...}, "search": {...}}`

- [ ] **Step 1: 写失败测试**

覆盖：flash 第 81 次 `ok=False, exhausted="flash"`；pro 第 51 次同理；search 第 31 次同理；`pro + web_search` 使 `pro` 与 `search` 各 +1；`search` 已满而 `pro` 未满时 `ok=False` 且 `pro` 计数**未增加**（回滚断言）；跨日（注入 `now_utc` 为次日的同一时刻）计数归零。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现**

键：`quota:{user_id}:{YYYY-MM-DD(Asia/Shanghai)}:{book}`。日期用 `now_utc.astimezone(ZoneInfo("Asia/Shanghai"))`。TTL 用 `seconds_until_next_beijing_midnight(now_utc) + 60`。

Lua（`redis.eval`）语义：对传入的 `(key, limit)` 对依次 `INCR` 并在首次 `INCR` 时 `EXPIRE`；任一超过 limit 则把已 INCR 的全部 `DECR` 后返回超限序号与当前三本读数；全部通过则返回 `0` 与三本读数。返回值用 `[flag, used_flash, used_pro, used_search]` 编码，Python 侧组装 `QuotaResult`。

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add backend/app/services/quota.py backend/app/routers/quota.py backend/tests/test_quota.py
git commit -m "feat(backend): redis lua quota with rollback"
```

---

### Task 5: 对话 CRUD 路由

**Files:**
- Create: `backend/app/routers/conversations.py`
- Modify: `backend/app/main.py`, `backend/app/schemas.py`（加 `ConversationOut`、`ConversationDetailOut`、`MessageOut`）
- Test: `backend/tests/test_conversations.py`

**Interfaces:**
- Produces:
  - `GET /api/conversations` → `[{id, title, updated_at}]`（按 `updated_at` 倒序）
  - `POST /api/conversations` → `{id, title: "新对话"}`
  - `GET /api/conversations/{id}` → `{id, title, messages: [...]}`
  - `DELETE /api/conversations/{id}` → 204
  - 内部辅助 `async def get_owned_conversation(conv_id, user, session) -> Conversation`（非本人 404），供 Task 6 复用

- [ ] **Step 1: 写失败测试（含 Review Focus 4）**

覆盖：新建返回 title「新对话」；列表只含本人会话且倒序；读/删他人会话 → 404；删除后列表不含、messages 被删；未登录访问 → 401。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现**

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add backend/app/routers/conversations.py backend/app/schemas.py backend/tests/test_conversations.py
git commit -m "feat(backend): conversation CRUD scoped to owner"
```

---

### Task 6: LLM 服务与 SSE 消息流

**Files:**
- Create: `backend/app/services/llm.py`, `backend/app/routers/chat.py`
- Modify: `backend/app/main.py`, `backend/app/config.py`（无需改）
- Test: `backend/tests/test_chat_sse.py`

**Interfaces:**
- Consumes: `get_owned_conversation`（Task 5）、`quota.consume`（Task 4）
- Produces:
  - `services/llm.py`: `def build_client() -> AsyncOpenAI`；`async def stream_completion(*, model: str, messages: list[dict], web_search: bool) -> AsyncIterator[LLMEvent]`，`LLMEvent` 为 `{"type": "delta", "text": str}` 或 `{"type": "usage", "usage": dict}` 或 `{"type": "error", "message": str}`
  - `routers/chat.py`: `POST /api/conversations/{id}/messages` → `StreamingResponse`

- [ ] **Step 1: 写失败测试（含 Review Focus 1~5）**

用 `monkeypatch` 替换 `services.llm.stream_completion` 为受控异步生成器。

覆盖：
- 正常：收到 `delta*` 后 `done`；assistant 消息落库且 `is_complete=True`、`token_count` 等于 mock usage 的 completion_tokens；`usage_events` 有对应行且 `model`/`search_count` 正确。
- `model` 透传：mock 捕获收到的 `model` 参数等于请求值；不在白名单的 `model` → 422。
- 空内容 `/   /` → 422；8001 字符 → 422；用户消息原文入库（不做 trim 后存储）。
- `web_search=True` 时 builder 收到 `tools`（断言 mock 记录的参数中 `tools` 非空），`False` 时为空。
- 流中抛异常：已收部分入库且 `is_complete=False`，收到 `error` 事件。
- 无 usage：`token_count is None`，仍收到 `done`。
- 上游异常文案：mock `stream_completion` 抛 SDK 异常，断言前端收到 `error` 事件的 `message` 为「生成中断，请重新发送」，且响应体/错误文案中不出现 `api_key`、`sk-` 等字样。
- 空/全空白 content → 422 且不落库、不扣额度。
- 超 8000 字符 → 422。
- 额度耗尽 → 429，body 含 `reason="quota"`，且不落库。
- 防抖：连续两次请求，第二次 429 `reason="debounce"`，且第二次不落库、不扣额度。
- 他人会话 → 404。
- 首条消息把 title 设为 content 前 30 字（超过 30 字截断），并更新 `updated_at`。
- 上下文只取最近 20 条。
- 停止生成（模拟 `asyncio.CancelledError`）：已收部分入库 `is_complete=False`，且 `usage_events` 仍有一行（token 为 None）。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现 `services/llm.py`**

```python
client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
kwargs = dict(model=model, messages=messages, stream=True,
              stream_options={"include_usage": True},
              extra_body={"thinking": {"type": "disabled"}})
if web_search:
    kwargs["tools"] = [{"type": "deepseek_web_search"}, {"type": "deepseek_read_url"}]
```

遍历 `await client.chat.completions.create(**kwargs)`：`chunk.choices[0].delta.content` 非空则 yield delta；`chunk.usage` 非空则 yield usage。捕获 SDK 异常并 yield error（文案固定「生成中断，请重新发送」，不暴露原始错误）。

- [ ] **Step 4: 实现 `routers/chat.py`**

顺序：404 校验 → 参数校验（`model in allowed`、`web_search` bool、`content.strip()` 非空且 `len<=8000`）→ 防抖（`redis.set(key, 1, nx=True, px=1000)`，失败 429 `reason="debounce"`）→ `quota.consume`（失败 429 `reason="quota"`）→ 落库 user 消息与 title/updated_at → 取最近 20 条 → 返回 `StreamingResponse`。

生成器内部：累积 `parts`；遇 delta 则 `yield f"event: delta\ndata: {json.dumps({'text': t})}\n\n"`；遇 usage 则记录；结束后在 `finally` 中落库 assistant 消息与 `usage_events`，成功路径先 yield `done`（含 usage 与 `quota.snapshot`）。`except asyncio.CancelledError: raise` 显式重抛。

`headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}`，`media_type="text/event-stream"`。

- [ ] **Step 5: 运行通过**

- [ ] **Step 6: 提交**

```bash
git add backend/app/services/llm.py backend/app/routers/chat.py backend/tests/test_chat_sse.py
git commit -m "feat(backend): streaming chat with quota, debounce and abort handling"
```

---

### Task 7: 用户自助邀请码路由

**Files:**
- Create: `backend/app/routers/invites.py`
- Modify: `backend/app/main.py`, `backend/app/schemas.py`
- Test: `backend/tests/test_invite_routes.py`

**Interfaces:**
- Consumes: `services.invites.generate_code/count_today_by_creator`
- Produces:
  - `GET /api/invites` → `[{code, used_by_display_name, used_at, created_at}]`（仅本人生成）
  - `POST /api/invites` → `{code}`

- [ ] **Step 1: 写失败测试**

覆盖：生成 1 个返回 12 位码且 `created_by == 本人`；同日第 4 个 → 429；`GET` 只含本人生成的行（他人生成的不可见）；已用码在 `GET` 中 `used_by_display_name` 为使用者昵称、未用为 `null`；未登录 → 401。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现**

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add backend/app/routers/invites.py backend/app/schemas.py backend/tests/test_invite_routes.py
git commit -m "feat(backend): self-service invite codes (3/day)"
```

---

### Task 8: 管理 CLI

**Files:**
- Create: `backend/app/cli.py`
- Test: `backend/tests/test_cli.py`

**Interfaces:**
- Produces:
  - `python -m app.cli create-invite [--note TEXT] [--count N]`
  - `python -m app.cli list-invites`
  - `python -m app.cli usage-report [--day YYYY-MM-DD | --from --to]`
  - 可测试函数：`async def usage_summary(session, day_from: date, day_to: date) -> list[dict]`

- [ ] **Step 1: 写失败测试 `test_cli.py`**

覆盖：`usage_summary` 按用户+模型分组，sum 出 `requests`、`prompt_tokens`、`completion_tokens`、`search_count`；token 为 None 的行计入 `no_usage_count`；日期区间过滤正确。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现 CLI**

用 `argparse` 子命令 + `asyncio.run`。输出为简单表格（每行一用户）。成本估算用常量表：

```python
PRICE = {  # 元 / 百万 tokens（空闲时段价，估算用）
  "deepseek-flash": {"input_miss": 1.0, "input_hit": 0.02, "output": 4.0},
  "deepseek-v4-pro": {"input_miss": 4.5, "input_hit": 0.15, "output": 13.5},
}
SEARCH_PRICE_PER_1000 = 5.0
```

（`usage_events` 未记缓存命中数，估算按 `input_miss` 计，输出加「约」字样。）

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add backend/app/cli.py backend/tests/test_cli.py
git commit -m "feat(backend): admin cli for invites and usage report"
```

---

## Phase 2：前端

### Task 9: 前端骨架、axios 客户端、路由与登录态

**Files:**
- Create: `frontend/`（Vite 模板产物）、`frontend/src/api/client.ts`、`frontend/src/api/auth.ts`、`frontend/src/auth/AuthContext.tsx`、`frontend/src/App.tsx`、`frontend/src/main.tsx`、`frontend/src/styles.css`、`frontend/vite.config.ts`、`frontend/src/api/client.test.ts`
- Test: `frontend/src/api/client.test.ts`

**Interfaces:**
- Produces:
  - `client.ts`: `api`（axios 实例）、`setUnauthorizedHandler(fn)`、`ApiError`、`normalizeError`
  - `auth.ts`: `login(email, password)`、`register(payload)`、`logout()`、`me()`
  - `AuthContext.tsx`: `AuthProvider`、`useAuth()` → `{user, loading, setUser}`
  - 路由：`/login`、`/register`（未登录区）、`/`、`/invites`（ProtectedRoute）

- [ ] **Step 1: 建项目并装依赖**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install axios react-router-dom react-markdown remark-gfm rehype-highlight
npm install -D tailwindcss @tailwindcss/vite vitest @testing-library/react @testing-library/jest-dom jsdom
```

- [ ] **Step 2: 配置 `vite.config.ts`**

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: { "/api": "http://localhost:8000" } },
});
```

`styles.css` 首行为 `@import "tailwindcss";`。`vitest` 在 `vite.config.ts` 里配 `test: { environment: "jsdom", setupFiles: ["./src/test-setup.ts"] }`。

- [ ] **Step 3: 写失败测试 `client.test.ts`**

覆盖 `normalizeError`：有 `detail` 时取 `detail`；429 时 `code="QUOTA"`；无响应时 `code="NETWORK"` 且文案为「网络连接失败，请稍后重试」。

- [ ] **Step 4: 运行确认失败**（`npx vitest run src/api/client.test.ts`）

- [ ] **Step 5: 实现 `client.ts` 与 `auth.ts`**

`api = axios.create({ baseURL: "", withCredentials: true, timeout: 15000 })`；响应拦截器 401 调 `unauthorizedHandler`（模块级变量，默认 no-op）并归一化错误；`/auth/login` 请求配置 `{ headers: { "X-Skip-Auth-Redirect": "1" } }`（拦截器读 `err.config?.headers` 判断跳过）。

- [ ] **Step 6: 实现 `AuthContext` 与 `App` 路由**

`AuthProvider` 首次 `me()`：成功 setUser，401 则清空。`ProtectedRoute`：`loading` 时显示加载态，无 user 时 `<Navigate to="/login" />`。挂载时 `setUnauthorizedHandler(() => { setUser(null); })`，由路由根据 user 为 null 自动跳转（避免在拦截器里用 navigate）。

- [ ] **Step 7: 运行通过**

- [ ] **Step 8: 提交**

```bash
git add frontend
git commit -m "feat(frontend): scaffold, axios client, auth context and routes"
```

---

### Task 10: 登录与注册页

**Files:**
- Create: `frontend/src/pages/LoginPage.tsx`, `frontend/src/pages/RegisterPage.tsx`
- Test: `frontend/src/pages/RegisterPage.test.tsx`

**Interfaces:**
- Consumes: `api/auth` 的 `login`/`register`

- [ ] **Step 1: 写失败测试**

断言：注册表单空提交时按钮禁用（或校验提示）；填写邀请码后调用 `register`，成功时调用 `setUser`；后端返回 400 时显示 `detail` 文案。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现两页**

字段与后端契约一致：注册 `{email, password, display_name, invite_code}`；登录 `{email, password}`。错误展示后端 `detail`；页脚互链。

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add frontend/src/pages
git commit -m "feat(frontend): login and register pages"
```

---

### Task 11: 聊天页外壳——对话列表与额度组件

**Files:**
- Create: `frontend/src/api/conversations.ts`, `frontend/src/api/quota.ts`, `frontend/src/components/ChatLayout.tsx`, `frontend/src/components/Sidebar.tsx`, `frontend/src/components/QuotaWidget.tsx`, `frontend/src/pages/ChatPage.tsx`
- Test: `frontend/src/components/QuotaWidget.test.tsx`, `frontend/src/components/Sidebar.test.tsx`

**Interfaces:**
- Produces:
  - `conversations.ts`: `listConversations()`, `createConversation()`, `getConversation(id)`, `deleteConversation(id)`
  - `quota.ts`: `getQuota()` → `QuotaResponse`
  - `Sidebar` props: `{items, currentId, onSelect, onCreate, onDelete, onOpenInvites}`
  - `QuotaWidget` props: `{quota: QuotaResponse | null, onRefresh}`

- [ ] **Step 1: 写失败测试**

`QuotaWidget`：渲染三行 `Flash`/`V4-Pro`/`联网`，剩余 0 的行带 `text-red-` 类。`Sidebar`：渲染列表、当前项高亮、点击删除触发 `onDelete`。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现组件与 `ChatPage` 骨架**

`ChatPage` 负责：加载会话列表、当前会话详情、额度；`Sidebar` 底部「邀请朋友」链接到 `/invites`。布局按前端设计第五节。

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): sidebar, conversation list and quota widget"
```

---

### Task 12: SSE 解析、发送逻辑、停止生成与防抖

**Files:**
- Create: `frontend/src/lib/sse.ts`, `frontend/src/api/chat.ts`, `frontend/src/hooks/useChat.ts`, `frontend/src/components/MessageList.tsx`, `frontend/src/components/MessageBubble.tsx`, `frontend/src/components/Composer.tsx`, `frontend/src/components/ErrorBanner.tsx`
- Test: `frontend/src/lib/sse.test.ts`, `frontend/src/hooks/useChat.test.tsx`

**Interfaces:**
- Produces:
  - `sse.ts`: `async function* readSSE(body: ReadableStream<Uint8Array>): AsyncGenerator<{event: string; data: string}>`
  - `chat.ts`: `sendMessage(conversationId, payload, signal, onEvent)`（内部用 fetch）
  - `useChat.ts` → `{messages, streaming, send, stop, canSend, error}`
  - `MessageBubble` props: `{role, content, model, webSearch, isComplete, streaming}`

- [ ] **Step 1: 写 `sse.test.ts`（Review Focus 1 的解析侧）**

覆盖：单事件整段；一个事件跨两块（半包）；`data:` 多行拼接；空行分隔多个事件；`done` 后停止；`error` 事件取出 message。

- [ ] **Step 2: 写 `useChat.test.tsx`**

mock fetch 返回受控流。覆盖：delta 追加到气泡；`done` 后调用额度刷新；`stop()` 后停止追加且气泡标记「已停止生成」；1 秒内 `canSend` 为 false，1 秒后 true；429 `reason="quota"` 显示额度提示、`reason="debounce"` 显示轻提示且不刷新额度。

- [ ] **Step 3: 运行确认失败**

- [ ] **Step 4: 实现 `sse.ts`**

累积 `buf`，按 `\n\n` 切块，块内逐行解析 `event:`/`data:`，`data` 多行以 `\n` 连接；仅对 `event` 非空的块 yield。处理 `\r\n` 兼容。

- [ ] **Step 5: 实现 `chat.ts` 与 `useChat.ts`**

`chat.ts`：先 `if (!res.ok)` 读 JSON 取 `detail`/`reason` 并抛 `ApiError`；再 `if (!res.body)` 抛错；否则 `readSSE` 转发事件。`useChat`：`AbortController` 存 ref；`stop()` 调用 `abort()`；`canSend` 由 `lastSentAt + 1000` 控制。

- [ ] **Step 6: 实现消息区、气泡、Composer、错误条**

气泡用 `react-markdown` + `remark-gfm` + `rehype-highlight`；顶部标注 model 与「🌐 联网」；`isComplete === false` 显示「已停止生成」/「生成中断」。Composer：Enter 发送、Shift+Enter 换行、发送中按钮变「停止」、模型下拉（localStorage `preferred-model`）、联网开关（`web-search-enabled`）。

- [ ] **Step 7: 运行通过**

- [ ] **Step 8: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): SSE streaming, stop button and debounce"
```

---

### Task 13: 邀请码页

**Files:**
- Create: `frontend/src/api/invites.ts`, `frontend/src/pages/InvitesPage.tsx`
- Test: `frontend/src/pages/InvitesPage.test.tsx`

**Interfaces:**
- Produces: `getInvites()`, `createInvite()`；页面路由 `/invites`

- [ ] **Step 1: 写失败测试**

覆盖：空状态文案；点击生成后列表新增一项；已用项显示「已被 昵称 使用」；429 时按钮附近显示「今日名额已用完」。

- [ ] **Step 2: 运行确认失败**

- [ ] **Step 3: 实现页面**（复制按钮用 `navigator.clipboard.writeText`，失败降级为选中）

- [ ] **Step 4: 运行通过**

- [ ] **Step 5: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): invites page with copy and daily limit"
```

---

### Task 14: 端到端联调、README 与手动验收

**Files:**
- Modify: `README.md`
- Create: `docs/manual-acceptance.md`

**Interfaces:**
- 无新接口。

- [ ] **Step 1: 全栈起服**

```bash
docker compose up -d
cd backend && alembic upgrade head && uvicorn app.main:app --reload --port 8000
cd frontend && npm run dev
```

- [ ] **Step 2: 生成管理员邀请码并注册**

```bash
cd backend && python -m app.cli create-invite --note "首测"
```

用该码在浏览器注册，确认被直接登录。

- [ ] **Step 3: 验证各项（真实 DeepSeek key）**

按 `docs/manual-acceptance.md` 逐条勾：流式输出可见；切 v4-pro 生效；开联网有结果；额度三行递减；「停止生成」能中断且刷新后消息标记为中断；连点两次只发出一条；生成邀请码第 4 个被拒；退出登录后访问 `/` 跳 `/login`。

- [ ] **Step 4: 跑全部后端与前端测试**

```bash
cd backend && pytest -v
cd frontend && npx vitest run
```

- [ ] **Step 5: 写 README**（一页：前置依赖、`cp .env.example .env`、起 compose、迁移、启动两端、邀请码命令、常见问题）

- [ ] **Step 6: 提交**

```bash
git add README.md docs/manual-acceptance.md
git commit -m "docs: setup guide and manual acceptance checklist"
```

---

## 完成标准

- `pytest -v` 全绿；`npx vitest run` 全绿。
- `docs/manual-acceptance.md` 全部勾选通过。
- 额度三本账、防抖、停止生成、邀请码三者在真实环境中验证过。
- 无密钥出现在前端代码、构建产物或响应体。
