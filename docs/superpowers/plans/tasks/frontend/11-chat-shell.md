# Task 11：聊天页外壳——对话列表与额度组件

**Files:**
- Create: `frontend/src/api/conversations.ts`, `frontend/src/api/quota.ts`, `frontend/src/components/Sidebar.tsx`, `frontend/src/components/QuotaWidget.tsx`, `frontend/src/components/ChatLayout.tsx`, `frontend/src/pages/ChatPage.tsx`
- Modify: `frontend/src/App.tsx`
- Test: `frontend/src/components/QuotaWidget.test.tsx`, `frontend/src/components/Sidebar.test.tsx`

**Interfaces:**
- Produces:
  - `conversations.ts`：`listConversations(): Promise<ConversationSummary[]>`、`createConversation(): Promise<ConversationSummary>`、`getConversation(id): Promise<ConversationDetail>`、`deleteConversation(id): Promise<void>`
  - 类型：`ConversationSummary = {id: number; title: string; updated_at: string}`；`Message = {id: number; role: "user" | "assistant"; content: string; model: string | null; web_search: boolean; is_complete: boolean; created_at: string}`；`ConversationDetail = {id: number; title: string; messages: Message[]}`
  - `quota.ts`：`getQuota(): Promise<QuotaResponse>`，`QuotaResponse = {flash: Book; pro: Book; search: Book}`，`Book = {limit: number; used: number; remaining: number}`
  - `Sidebar` props：`{items, currentId, onSelect, onCreate, onDelete, onOpenInvites}`
  - `QuotaWidget` props：`{quota: QuotaResponse | null, onRefresh}`
  - `ChatPage` 持有 conversations / currentId / messages / quota 状态（Task 12 在其内部接入流式）

## 全局约束

- 列表按 `updated_at` 倒序（后端已排好，前端不再重排）。
- 额度三行标签固定：`Flash`、`V4-Pro`、`联网`。
- 剩余为 0 的那一行用红色（`text-red-500`）。
- 删除当前会话后自动选中列表中下一个；无则清空主区。
- 侧栏底部「邀请朋友」链接到 `/invites`。
- **嵌套 `button` 是非法 HTML**：对话项不能写成「外层 button 里再放一个删除 button」。正确做法是外层 `<li>` 承担高亮样式，内层两个并列 button（一个选中、一个删除，删除按钮 `aria-label="删除 {title}"`）。测试断言高亮时要看 `li` 的 className。
- **额度组件显示 `remaining/limit`，不是 `used/limit`**：用户关心的是还剩多少。

- [x] **Step 1: 写失败测试**

实测 13 个测试：`QuotaWidget` 6 个（三标签、用尽标红、未用尽不红、显示 remaining/limit、null 加载态、刷新回调）；`Sidebar` 7 个（渲染列表、当前项高亮、选中回调、删除不触发选中、新建回调、邀请链接、空状态）。

- [x] **Step 2: 运行，确认失败**

Run: `npx vitest run src/components`
Expected: FAIL（组件不存在）—— 实测 2 个测试文件均失败。

- [x] **Step 3: 实现 API 模块**

四个函数都用 `api` 实例，`.then(r => r.data)`；`deleteConversation` 为 `api.delete(...).then(() => undefined)`。

- [x] **Step 4: 实现组件与 `ChatPage`**

- `QuotaWidget`：三行网格；`{remaining}/{limit}` 文本；`remaining === 0` 加红。
- `Sidebar`：顶部「新建对话」按钮；下接额度组件；再下为列表（`li` 高亮，内层两个并列按钮，删除按钮 `stopPropagation` 不需要因为有并列按钮）；底部「邀请朋友」。
- `ChatPage`：启动时并行拉 `listConversations()` 与 `getQuota()`；选中项变化时 `getConversation(id)`；新建后插入列表头并选中；删除当前对话后自动切到下一个。
- `ChatLayout`：左固定宽侧栏 + 右侧主区（消息区占位、输入区占位，Task 12 填充）。

- [x] **Step 5: 运行通过**

Run: `npx vitest run src/components`
Expected: PASS —— 实测 `13 passed`；全量 `30 passed`；`tsc -b --noEmit` 0 错误；`npm run build` 成功。

**真实 HTTP 端到端验证**：
- 额度接口返回 `{flash:{limit:80,used:0,remaining:80}, pro:…, search:…}`，与 `QuotaResponse` 类型完全匹配
- 新建对话 → `{id:1,title:"新对话",updated_at:…}`，列表接口返回同形状

- [x] **Step 6: 提交**

```bash
git add frontend/src
git commit -m "feat(聊天页布局与额度展示):step 4 - 实现侧栏、额度组件与对话列表加载"
```
