# Task 01：后端骨架、配置、数据库与迁移

**Files:**
- Create: `backend/pyproject.toml`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/app/models.py`, `backend/app/main.py`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/0001_initial.py`
- Test: `backend/tests/conftest.py`, `backend/tests/test_models.py`

**Interfaces:**
- Consumes: Task 00 的 MySQL / `.env.example`
- Produces:
  - `app.config.Settings`（与 `.env.example` 键名一致）与单例 `settings`
  - `app.config.settings.allowed_models_list`（`list[str]`）
  - `app.db.Base`、`app.db.engine`、`app.db.SessionLocal`、`async def get_session() -> AsyncIterator[AsyncSession]`
  - `app.models.User / InviteCode / Conversation / Message / UsageEvent`
  - `app.main.app`，含 `GET /api/health` → `{"ok": true}`

## 全局约束

- 额度、JWT、超时等常量不在本任务实现；本任务只搭骨架。
- 表字段严格对齐 `../../specs/2026-12-19-ai-chat-backend-design.md` 第五节，不得增删列。
- 所有表 `utf8mb4`。
- **MySQL 8 认证**：`caching_sha2_password` 在非 TLS 本地连接下需要 `connect_args={"allow_public_key_retrieval": True}`，并需安装 `cryptography` 包。两处（`app/db.py` 的 engine 与测试 engine）都要设。
- **pytest 事件循环**：`pyproject.toml` 必须设 `asyncio_default_fixture_loop_scope = "session"` 与 `asyncio_default_test_loop_scope = "session"`，避免 session 级 fixture 与 function 级测试跨两个事件循环使用同一连接池。
- **测试清理顺序**：必须按 `messages → conversations → usage_events → invite_codes → users` 逐表 DELETE，最后一次 commit。顺序错了会因外键约束一直等锁。

- [x] **Step 1: 建目录、虚拟环境、装依赖**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
mkdir -p backend/app/routers backend/app/services backend/tests backend/alembic/versions
cd backend && python -m venv .venv && . .venv/Scripts/activate
```

`pyproject.toml` 依赖：`fastapi`、`uvicorn[standard]`、`sqlalchemy[asyncio]`、`asyncmy`、`cryptography`、`pymysql`、`alembic`、`pydantic-settings`、`pyjwt`、`argon2-cffi`、`redis`、`openai`、`httpx`；dev：`pytest`、`pytest-asyncio`、`anyio`。

```bash
pip install -e ".[dev]"
```

- [x] **Step 2: 写 `app/config.py`**

字段：`deepseek_api_key: str = ""`、`deepseek_base_url`、`database_url`、`test_database_url`、`redis_url`、`app_origin`、`daily_limit_flash=80`、`daily_limit_pro=50`、`daily_limit_search=30`、`daily_invite_limit=3`、`jwt_secret`、`jwt_ttl_seconds=604800`、`allowed_models="deepseek-flash,deepseek-v4-pro"`。

- `model_config = SettingsConfigDict(env_file=".env", extra="ignore")`
- `@property allowed_models_list -> list[str]`：按逗号切分并 `strip()`
- `@field_validator("jwt_secret")`：`len < 32` 抛 `ValueError("JWT_SECRET 必须至少 32 字节")`

- [x] **Step 3: 写 `app/db.py`**

`engine = create_async_engine(settings.database_url, pool_pre_ping=True, connect_args={"allow_public_key_retrieval": True})`；`SessionLocal = async_sessionmaker(engine, expire_on_commit=False)`；`get_session` 依赖 `async with SessionLocal() as s: yield s`；`Base(DeclarativeBase)`。

- [x] **Step 4: 写 `app/models.py`**

| 表 | 列（类型/约束） |
|---|---|
| `users` | id BIGINT PK autoincrement；email VARCHAR(255) unique not null；password_hash VARCHAR(255) not null；display_name VARCHAR(60) not null；created_at DateTime |
| `invite_codes` | code VARCHAR(32) PK；note VARCHAR(100) null；created_by BIGINT FK users.id null；used_by BIGINT FK users.id null；used_at DateTime null；created_at DateTime |
| `conversations` | id；user_id FK not null；title VARCHAR(100) not null；created_at；updated_at；`Index("ix_conv_user_updated","user_id","updated_at")` |
| `messages` | id；conversation_id FK ondelete=cascade；role Enum('user','assistant')；content Text；model VARCHAR(40) null；web_search Boolean default False；token_count Integer null；is_complete Boolean default True；created_at；`Index("ix_msg_conv_id","conversation_id","id")` |
| `usage_events` | id；user_id FK；day Date；model VARCHAR(40)；prompt_tokens Integer null；completion_tokens Integer null；search_count Integer default 0；created_at；`Index("ix_usage_user_day","user_id","day")` |

`created_at` 默认 `datetime.now(timezone.utc)`。`invite_codes` 额外加 `Index("ix_invite_creator_created","created_by","created_at")`（支撑每日自助生成计数）。

- [x] **Step 5: 写 Alembic 初始迁移**

`alembic init alembic`（若目录已存在且为空的，手写 `alembic.ini`、`env.py`、`script.py.mako`）；`env.py` 从 `app.config.settings` 取 URL（同步迁移用 `mysql+pymysql`，即把 `+asyncmy` 换成 `+pymysql`）；`target_metadata = Base.metadata`。用 `alembic revision --autogenerate -m "initial schema"` 生成，核对每个 `op.create_table` 与上面的列一一对应，索引齐全。

- [x] **Step 6: 写 `app/main.py`**

```python
from fastapi import FastAPI
app = FastAPI(title="AI Chat API")

@app.get("/api/health")
async def health() -> dict:
    return {"ok": True}
```

- [x] **Step 7: 写 `tests/conftest.py`**

要点（按此实现，命名固定）：
- **不使用** `event_loop_policy` fixture（会与 pytest-asyncio 的 session 作用域冲突，报 `ScopeMismatch`）。
- 所有 async fixture 用 `@pytest_asyncio.fixture(loop_scope="session")`；pyproject 里已设默认作用域为 session。
- session 级 `engine_test`：`create_async_engine(settings.test_database_url, poolclass=NullPool, connect_args={"allow_public_key_retrieval": True})`，进入时 `Base.metadata.create_all`，退出 `drop_all` 后 `dispose()`。
- session 级 `session_factory`：`async_sessionmaker(engine_test, expire_on_commit=False, class_=AsyncSession)`。
- function 级 `session`：`async with session_factory() as s: yield s`，结束后**按序**清理：`messages → conversations → usage_events → invite_codes → users`，逐表 `delete()`，最后 `commit()`。
- function 级 `redis`：`redis.asyncio.from_url(settings.redis_url, decode_responses=True)`，`await r.flushdb()`，结束时 `flushdb()` + `aclose()`。
- function 级 `client`：`httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": settings.app_origin})`；用 `app.dependency_overrides[get_session]` 注入 `session`；结束后清空 overrides。
- function 级 `raw_client`：同上但**不带** Origin 头，供 Origin 守卫测试使用。
- 辅助函数 `async def create_user(session, email="a@b.c", display_name="A") -> User`：后续任务复用。

- [x] **Step 8: 写 `tests/test_models.py`**

```python
async def test_user_email_roundtrip(session):
    u = User(email="hello@example.com", password_hash="x", display_name="小王")
    session.add(u); await session.commit()
    got = await session.scalar(select(User).where(User.email == "hello@example.com"))
    assert got is not None and got.id == u.id and got.display_name == "小王"

async def test_delete_conversation_cascades_messages(session):
    # 建 user → conversation → 2 条 message，delete conversation，commit
    # 断言 messages count == 0
```

- [x] **Step 9: 跑迁移与测试**

```bash
cd backend
alembic upgrade head
pytest tests/test_models.py -v
```
Expected: `2 passed`。

- [x] **Step 10: Commit**

```bash
git add backend
git commit -m "feat(后端骨架与数据库迁移):step 1-10 - 建立配置、模型、迁移与健康检查"
```

> 说明：本 task 的 Step 1–6 是同一组骨架文件，首次提交合为一条；后续 task 恢复「每 step 一条提交」。
