# Task 03：认证（JWT + argon2）与 auth 路由

**Files:**
- Create: `backend/app/services/auth.py`, `backend/app/schemas.py`, `backend/app/deps.py`, `backend/app/routers/__init__.py`, `backend/app/routers/auth.py`, `backend/app/middleware.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_auth.py`, `backend/tests/test_origin.py`

**Interfaces:**
- Consumes: `services.invites.consume_code(session, code, user_id)`（Task 02）
- Produces:
  - `services/auth.py`：`hash_password(pw: str) -> str`、`verify_password(pw: str, hash: str) -> bool`、`create_access_token(user_id: int) -> tuple[str, datetime]`、`decode_access_token(token: str) -> int`（失败抛 `InvalidTokenError`）
  - `deps.py`：`get_current_user(session: AsyncSession, request: Request) -> User`，失败 `HTTPException(401, "请先登录")`
  - `schemas.py`：`RegisterIn(email, password, display_name, invite_code)`、`LoginIn(email, password)`、`UserOut(id, email, display_name)`
  - `middleware.py`：`OriginGuardMiddleware`
  - 路由：`POST /api/auth/register`、`POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`

## 全局约束

- JWT：HS256，`sub=str(user_id)`，`iat`，`exp=now+jwt_ttl_seconds`，`jti` 随机；解码算法白名单只允许 `["HS256"]`。
- Cookie：`access_token`，`httponly=True`，`samesite="lax"`，`path="/"`，`max_age=settings.jwt_ttl_seconds`；生产（`app_origin` 以 `https` 开头）时 `secure=True`。
- 邮箱 `strip().lower()`；密码最少 8 位（不足 422 或 400 均可，但要用 Pydantic 校验统一为 422）。
- 邮箱不存在与密码错误必须返回**同一句**「邮箱或密码不正确」、同一状态码 401。
- 响应体**不含 token**；返回 `{id, email, display_name}`。
- Origin 守卫：非 `GET/HEAD/OPTIONS` 请求，`Origin` 必须等于 `settings.app_origin`，否则 403。
- **`EmailStr` 需要 `email-validator` 包**（已加入 `pyproject.toml`），否则 Pydantic 在导入时抛错。
- **本任务不引入 Redis**：Redis 初始化属于 Task 04，`deps.py` 只提供 `get_current_user`，不得顺手加 `get_redis`/`init_redis`。
- **登出返回**：不要返回 FastAPI 注入的 `Response` 对象（会与 `status_code=204` 冲突，httpx 侧报 `assert status_code is not None`），显式构造 `Response(status_code=204)` 并 `delete_cookie`。

## 失败路径（必须写测试）

1. 重复邮箱 → 400
2. 无效 / 已使用邀请码 → 400
3. 未登录访问 `/api/auth/me` → 401
4. 篡改签名的 token → 401
5. 过期 token → 401
6. 缺 Origin / Origin 不匹配的 POST → 403
7. token 的 `sub` 指向不存在的用户 → 401
8. 密码过短 → 422
9. 响应体与 cookie 中都不应泄露 token 明文

- [x] **Step 1: 写失败测试 `tests/test_auth.py`**

```python
async def test_register_duplicate_email_400(client, session):
    # 先注册一次成功，再注册同邮箱
    ...
    assert r2.status_code == 400

async def test_register_bad_invite_400(client):
    r = await client.post("/api/auth/register",
        json={"email": "a@b.c", "password": "12345678",
              "display_name": "A", "invite_code": "NOPE"})
    assert r.status_code == 400

async def test_register_sets_httponly_cookie(client, session):
    # 用管理员码注册，断言 r.cookies 含 access_token 且 Set-Cookie 头含 HttpOnly
    ...

async def test_login_wrong_password_same_message(client, session):
    # 已注册用户，错误密码 → 401, detail == "邮箱或密码不正确"
    # 不存在邮箱 → 同样 401, 同样 detail

async def test_me_without_cookie_401(client):
    assert (await client.get("/api/auth/me")).status_code == 401

async def test_me_tampered_token_401(client, session):
    # 把 cookie 值改掉最后一个字符
    ...

async def test_me_expired_token_401(client):
    # 手工构造 exp 在过去的 token 写入 cookie
    ...
```

- [x] **Step 2: 写失败测试 `tests/test_origin.py`**

```python
async def test_post_without_origin_403(client):
    r = await client.post("/api/auth/login", json={"email":"a@b.c","password":"12345678"})
    assert r.status_code == 403

async def test_post_with_bad_origin_403(client):
    r = await client.post("/api/auth/login", headers={"Origin":"http://evil.example"},
                          json={"email":"a@b.c","password":"12345678"})
    assert r.status_code == 403

async def test_health_get_without_origin_200(client):
    assert (await client.get("/api/health")).status_code == 200
```

> 测试 client 需要能带 cookie 并发出 Origin 头：在 `conftest.py` 的 `client` fixture 里把 `Origin` 设为 `settings.app_origin`，cookie 由 `httpx.AsyncClient` 自动保存；另需一个 `raw_client` 不带默认 Origin，供本文件使用。

- [x] **Step 3: 运行，确认失败**

Run: `pytest tests/test_auth.py tests/test_origin.py -v`
Expected: FAIL（404 / 导入失败）

- [x] **Step 4: 实现**

- `services/auth.py`：模块级 `_hasher = PasswordHasher()`；`create_access_token` 返回 `(token, expires_at)`；`decode_access_token` 捕获 `jwt.PyJWTError` 抛自定义 `InvalidTokenError`。
- `routers/auth.py` 注册：`session.add(user)` + `await session.flush()` 拿到 `user.id` → `await consume_code(session, code, user.id)` → 一次 `await session.commit()`；`IntegrityError` 于邮箱唯一约束 → 400「该邮箱已注册」；`ValueError` 于邀请码 → 400 原样透出「邀请码无效或已被使用」。
- `middleware.py`：`OriginGuardMiddleware(BaseHTTPMiddleware)`，`dispatch` 里判断方法与 Origin。
- `main.py`：`app.add_middleware(OriginGuardMiddleware)` 与 `app.include_router(auth.router)`。
- `deps.py` `get_current_user`：cookie 缺 → 401；`decode` 失败 → 401；`session.get(User, id)` 为空 → 401。

- [x] **Step 5: 运行通过**

Run: `pytest tests/test_auth.py tests/test_origin.py -v`
Expected: PASS —— 实测 `25 passed in 2.79s`；全量 `pytest -v` 为 `37 passed in 3.67s`。

- [x] **Step 6: 提交**

```bash
git add backend/app backend/tests backend/pyproject.toml
git commit -m "feat(认证与登录接口):step 4 - 实现 JWT 认证、注册登录登出与 Origin 守卫"
```

实测另有一条修正提交 `5dac10c`：移除了误加的 Redis 初始化（属 Task 04 职责）。
