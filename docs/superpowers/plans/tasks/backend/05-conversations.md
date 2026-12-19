# Task 05：对话 CRUD 路由

**Files:**
- Create: `backend/app/routers/conversations.py`
- Modify: `backend/app/main.py`, `backend/app/schemas.py`
- Test: `backend/tests/test_conversations.py`

**Interfaces:**
- Consumes: `deps.get_current_user`（Task 03）
- Produces:
  - `GET /api/conversations` → `[{id, title, updated_at}]`，按 `updated_at` 倒序，仅本人
  - `POST /api/conversations` → `{id, title: "新对话"}`
  - `GET /api/conversations/{id}` → `{id, title, messages: [{id, role, content, model, web_search, is_complete, created_at}]}`
  - `DELETE /api/conversations/{id}` → `204`
  - `async def get_owned_conversation(session, conv_id: int, user: User) -> Conversation`（非本人或不存在 → `HTTPException(404, "对话不存在")`），**Task 06 复用**

## 全局约束

- 非本人资源一律 404，不返回 403，不泄露是否存在。
- 不实现分页。
- 新建时不落任何 message，title 固定「新对话」（首条消息时由 Task 06 覆盖）。
- 删除为硬删除，messages 由 FK `ON DELETE CASCADE` 清除（建表时已设）。

- [ ] **Step 1: 写失败测试 `tests/test_conversations.py`**

```python
async def test_create_returns_default_title(client, auth_headers):
    r = await client.post("/api/conversations", headers=auth_headers)
    assert r.status_code == 200
    assert r.json()["title"] == "新对话"

async def test_list_only_own_and_desc(client, session, auth_headers):
    # 用户 A 建 2 个（第二个更新 updated_at 更晚），用户 B 建 1 个
    # A 的列表长度为 2，且第一个是 updated_at 更晚的

async def test_get_other_users_conversation_404(client, session, auth_headers):
    # B 的会话 id 用 A 的 cookie 取 → 404

async def test_delete_other_users_conversation_404(client, session, auth_headers):
    # B 的会话 id 用 A 的 cookie 删 → 404，且 B 的会话仍然存在

async def test_delete_removes_messages(client, session, auth_headers):
    # 建会话 + 2 条 message，删除后 messages count == 0

async def test_unauthenticated_401(client):
    assert (await client.get("/api/conversations")).status_code == 401
```

> `auth_headers` 与 `session` 里的用户由 conftest 的辅助函数创建：建议在 `conftest.py` 加 `async def create_user(session, email) -> User` 与 `async def login_cookie(client, user) -> None`（直接用 `create_access_token` 写 cookie），各任务复用。

- [ ] **Step 2: 运行，确认失败**

Run: `pytest tests/test_conversations.py -v`
Expected: FAIL（404）

- [ ] **Step 3: 实现**

`schemas.py` 增 `MessageOut`、`ConversationOut`、`ConversationDetailOut`（字段与接口一致，`updated_at`/`created_at` 用 `datetime`）。
`routers/conversations.py` 四个路由 + `get_owned_conversation` 辅助（`select(Conversation).where(id==, user_id==current_user.id)`，无行 → 404）。
`main.py` 挂载。

- [ ] **Step 4: 运行通过**

Run: `pytest tests/test_conversations.py -v`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add backend/app/routers/conversations.py backend/app/schemas.py backend/tests/test_conversations.py
git commit -m "feat(backend): conversation CRUD scoped to owner"
```
