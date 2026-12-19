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

- [ ] **Step 1: 写失败测试 `tests/test_invite_routes.py`**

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

- [ ] **Step 2: 运行，确认失败**

Run: `pytest tests/test_invite_routes.py -v`
Expected: FAIL（404）。

- [ ] **Step 3: 实现**

`POST`：`count_today_by_creator(...) >= settings.daily_invite_limit` → 429；否则 `generate_code(session, current_user.id)` + commit。
`GET`：`select(InviteCode).where(created_by == current_user.id).order_by(created_at.desc())`，再 join `used_by` 取 `display_name`（可用一次 `select ... join(User)`，或取 id 后批量查昵称）。`schemas.py` 增 `InviteOut`、`InviteCreateOut`。

- [ ] **Step 4: 运行通过**

Run: `pytest tests/test_invite_routes.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add backend/app/routers/invites.py backend/app/schemas.py backend/tests/test_invite_routes.py
git commit -m "feat(backend): self-service invite codes"
```
