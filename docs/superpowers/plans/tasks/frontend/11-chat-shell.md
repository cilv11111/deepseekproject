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

- [ ] **Step 1: 写失败测试**

```tsx
// QuotaWidget.test.tsx
it("渲染三行并标红用尽项", () => {
  render(<QuotaWidget quota={{ flash: {limit:80, used:80, remaining:0},
                                pro: {limit:50, used:3, remaining:47},
                                search: {limit:30, used:0, remaining:30} }} onRefresh={()=>{}} />);
  expect(screen.getByText("Flash")).toBeInTheDocument();
  const flashRow = screen.getByText("0/80").closest("div");
  expect(flashRow?.className).toMatch(/text-red/);
});

// Sidebar.test.tsx
it("点击删除触发 onDelete 且不触发 onSelect", async () => { ... });
```

- [ ] **Step 2: 运行，确认失败**

Run: `npx vitest run src/components`
Expected: FAIL。

- [ ] **Step 3: 实现 API 模块**

四个函数都用 `api` 实例，`.then(r => r.data)`；`deleteConversation` 为 `api.delete(...).then(() => undefined)`。

- [ ] **Step 4: 实现组件与 `ChatPage`**

- `QuotaWidget`：三行网格；`{used}/{limit}` 文本；`remaining === 0` 加红。
- `Sidebar`：顶部「新建对话」按钮；下接额度组件；再下为列表（每项 hover 显示删除按钮，`stopPropagation` 防止同时触发选中）；底部「邀请朋友」。
- `ChatPage`：启动时并行拉 `listConversations()` 与 `getQuota()`；选中项变化时 `getConversation(id)`；新建后插入列表头并选中。
- `ChatLayout`：左固定宽侧栏 + 右侧主区（消息区占位、输入区占位，Task 12 填充）。

- [ ] **Step 5: 运行通过**

Run: `npx vitest run src/components`
Expected: PASS。

- [ ] **Step 6: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): sidebar, conversation list and quota widget"
```
