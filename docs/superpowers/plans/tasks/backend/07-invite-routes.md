# Task 07：用户自助邀请码路由

**Files:**
- Create: `backend/app/routers/invites.py`
- Modify: `backend/app/main.py`, `backend/app/schemas.py`
- Test: `backend/tests/test_invite_routes.py`

**Interfaces:**
- Consumes: `services.invites.generate_code` / `count_today_by_creator`（Task 02）、`deps.get_current_user`（Task 03）
- Produces:
  - `GET /api/invites` → `[{code, used_by_display_name, used_at, created_at}]`，仅 `created_by == 本人`
  - `POST /api/invites` → `{"code": "..."}`

## 全局约束

- 每日上限 `settings.daily_invite_limit`（默认 3），用 SQL 计数判断（北京时间当日）。
- 超限 → 429 `{"detail": "今日邀请码生成次数已用完"}`。
- `used_by_display_name`：未用为 `null`；已用为使用者 `display_name`（只给昵称，不给邮箱）。
- 用户看不到、也改不了他人生成的码。
- 未登录 → 401。
- **路由路径用 `""`**（`APIRouter(prefix="/api/invites")` 下 `""` → `/api/invites`），与 Task 05 同理。
- **`used_by_display_name` 要用一次批量查询**：先收集 `used_by` 的 id 集合，再 `select(User).where(User.id.in_(...))`，不要逐行懒加载（异步 ORM 里逐行访问关联会触发 `MissingGreenlet`）。
- **测试用独立的第二个客户端**：把 `conftest.py` 的 `client` fixture 复制成 `second_client`（同一套 dependency_overrides，但各自独立 cookie jar），用于模拟「另一个人注册」的场景。用一个客户端先 `login_as` 再换用户会污染 cookie 状态。

- [x] **Step 1: 写失败测试 `tests/test_invite_routes.py`**

实测 11 个测试（覆盖计划 5 个 + 列表形状、未使用项空值、不泄露邮箱、倒序、预置计数、未认证两个入口、空列表）。

```python
async def test_generate_returns_code(client, auth_headers):
    r = await client.post("/api/invites", headers=auth_headers)
    assert r.status_code == 200 and len(r.json()["code"]) == 12

async def test_fourth_generate_429(client, auth_headers):
    for _ in range(3):
        assert (await client.post("/api/invites", headers=auth_headers)).status_code == 200
    r = await client.post("/api/invites", headers=auth_headers)
    assert r.status_code == 429

async def test_list_only_own(client, session, auth_headers):
    # A 生成 1 个，B 生成 2 个；A 的列表长度 1

async def test_used_code_shows_display_name(client, session, auth_headers):
    # A 生成码，B 用它注册；A 的列表里该项 used_by_display_name == B.display_name

async def test_unauthenticated_401(client):
    assert (await client.get("/api/invites")).status_code == 401
```

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_invite_routes.py -v`
Expected: FAIL（404）—— 实测 `10 failed, 1 passed`。

- [x] **Step 3: 实现**

`POST`：`count_today_by_creator(...) >= settings.daily_invite_limit` → 429；否则 `generate_code(session, current_user.id)` + commit。
`GET`：`select(InviteCode).where(created_by == current_user.id).order_by(created_at.desc())`，再 join `used_by` 取 `display_name`（可用一次 `select ... join(User)`，或取 id 后批量查昵称）。`schemas.py` 增 `InviteOut`、`InviteCreateOut`。

- [x] **Step 4: 运行通过**

Run: `pytest tests/test_invite_routes.py -v`
Expected: PASS —— 实测 `11 passed in 1.74s`；全量 `108 passed in 8.85s`。

- [x] **Step 5: 提交**

```bash
git add backend/app backend/tests
git commit -m "feat(自助邀请码接口):step 3 - 实现每人每日限量的邀请码生成与本人列表"
```
