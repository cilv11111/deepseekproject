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
- **路由路径用 `""` 与 `"/{conv_id}"`**：`APIRouter(prefix="/api/conversations")` 下，列表与新建用 `""`（不用 `"/"`，否则 `/api/conversations/` 与 `/api/conversations` 会不匹配）；详情用 `"/{conv_id}"`。
- **测试夹具**：`conftest.py` 用 `auth_user` fixture（建用户 + `login_as` 写 cookie）代替计划里的 `auth_headers`；`login_as(client, user)` 供多用户场景显式登录。

## Review Focus 对应测试

- 越权（Review Focus 第 4 条）：`test_get_other_users_conversation_404` / `test_delete_other_users_conversation_404` / `test_list_does_not_leak_other_users`
- 边界：不存在的 id → 404；未登录四个接口全 401；列表倒序；消息字段形状；删除级联

- [x] **Step 1: 写失败测试 `tests/test_conversations.py`**

实测 14 个测试（覆盖计划 6 个 + 列表形状、消息字段形状、仅本人可见不泄露、id 不存在 404、删除两个入口的 404、四接口未登录）。

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_conversations.py -v`
Expected: FAIL（404）—— 实测 `11 failed, 3 passed`。

- [x] **Step 3: 实现**

`schemas.py` 增 `MessageOut`、`ConversationOut`、`ConversationDetailOut`。
`routers/conversations.py` 四个路由 + `get_owned_conversation` 辅助；详情按 `Message.id` 升序返回。
`main.py` 挂载 `conversations.router`。

- [x] **Step 4: 运行通过**

Run: `pytest tests/test_conversations.py -v`
Expected: PASS —— 实测 `14 passed in 1.53s`；全量 `68 passed in 4.59s`。

- [x] **Step 5: 提交**

```bash
git add backend/app backend/tests
git commit -m "feat(对话增删改查接口):step 3 - 实现本人范围内的对话列表、新建、详情与删除"
```
