# Task 12：SSE 解析、停止生成与防抖

**Files:**
- Create: `frontend/src/lib/sse.ts`, `frontend/src/api/chat.ts`, `frontend/src/hooks/useChat.ts`, `frontend/src/components/MessageList.tsx`, `frontend/src/components/MessageBubble.tsx`, `frontend/src/components/Composer.tsx`, `frontend/src/components/ErrorBanner.tsx`
- Modify: `frontend/src/pages/ChatPage.tsx`
- Test: `frontend/src/lib/sse.test.ts`, `frontend/src/hooks/useChat.test.tsx`

**Interfaces:**
- Produces:
  - `sse.ts`：`async function* readSSE(body: ReadableStream<Uint8Array>): AsyncGenerator<{event: string; data: string}>`
  - `chat.ts`：`sendMessage(conversationId, payload: {content: string; model: string; web_search: boolean}, signal: AbortSignal, onEvent: (e: {event: string; data: string}) => void): Promise<void>`
  - `useChat.ts` → `{messages, streaming: {active: boolean; text: string; stopped: boolean}, send(payload), stop(), canSend: boolean, error: string | null, clearError()}`
  - `MessageBubble` props：`{role, content, model, webSearch, isComplete, streaming}`
  - `Composer` props：`{onSend, onStop, busy, canSend, disabledReason?}`

## 全局约束

- SSE **必须**用 `fetch` + `ReadableStream`，不得用 axios（浏览器端 axios 基于 XHR，无法增量读取）。
- 事件格式：`event: <name>` + `data: <json>` + 空行；`data` 多行以 `\n` 拼接；兼容 `\r\n`。
- 事件名仅 `delta` / `done` / `error`。
- `429` 在 SSE 开始前以 JSON 返回，必须先判 `res.ok` 与 `content-type`。
- `reason="quota"` → 提示额度耗尽 + 刷新额度；`reason="debounce"` → 轻提示 + **不**刷新额度。
- 停止生成：`AbortController.abort()`；停止追加；气泡标记「已停止生成」；回到可输入。
- 防抖：`lastSentAt + 1000` 内 `canSend === false`。
- 空/纯空白内容不得发送。
- Enter 发送、Shift+Enter 换行；发送中按钮变「停止」。
- 模型选择持久化 `localStorage["preferred-model"]`；联网开关 `localStorage["web-search-enabled"]`。
- **`vi.useFakeTimers()` 必须在 `afterEach` 里 `vi.useRealTimers()` 还原**：只靠 `restoreAllMocks()` 不还原定时器，会污染后续所有测试（表现为 `result.current` 为 null）。
- **mock 的 `Response` 不会响应 `AbortSignal`**：真实 fetch 在 abort 时会中止 body 流，mock 不会。测停止生成必须在 fetch mock 里监听 `init.signal` 的 `abort` 事件并调用 `stream.cancel()`，否则 `send()` 永远等不到结束。
- **`act(async () => ...)` 必须被 await**：写成 `const p = act(async () => ...)` 而不 await，会污染 act 作用域，后续测试全部报错。
- **`StreamingState` 要记录本次请求的 `model` 与 `webSearch`**：气泡需要标注这一条用了什么模型、是否联网，不能写死常量。

## Review Focus 对应测试（本任务承担 5 项中的 3 项）

- SSE 半包 / 多行 data / `\r\n`
- 停止生成后停止追加并标记
- 429 两种 reason 分流
- 401 与空内容（本任务内不重复实现，但需保证不发送空内容）

- [x] **Step 1: 写失败测试 `src/lib/sse.test.ts`**

实测 8 个测试：单事件、半包拼接、同块多事件、多行 data、CRLF、`done` 后停止、`error` 后停止、无 event 行的块被忽略。

- [x] **Step 2: 写失败测试 `src/hooks/useChat.test.tsx`**

实测 9 个测试：delta 追加、`done` 回调、停止生成、1 秒防抖、空内容不发送、`quota` 429 触发刷新、`debounce` 429 轻提示、`error` 事件、`clearError`。

- [x] **Step 3: 运行，确认失败**

Run: `npx vitest run src/lib src/hooks`
Expected: FAIL —— 实测两个文件均因模块不存在失败。

- [x] **Step 4: 实现 `sse.ts`**

按空行切块 + `${buffer}` 累积缓冲；`done`/`error` 为终止事件，收到后 `reader.cancel()` 并停止产出；无 `event:` 行的块直接丢弃。

- [x] **Step 5: 实现 `chat.ts` 与 `useChat.ts`**

`chat.ts`：先判 `res.ok`（非 2xx 直接读 JSON 转 `normalizeError`），再 `readSSE` 转发事件。
`useChat`：`send` 检查 `canSend` 与内容非空 → 建 `AbortController` → 记录本次 `model`/`webSearch` → 逐事件处理 → `finally` 触发 `onStreamFinished`（刷新额度与对话）；非用户中断时进入 1 秒防抖。`stop()` 设 `stopped=true` 并 `abort()`。`AbortError` 静默。

- [x] **Step 6: 实现 UI 组件**

`MessageBubble`（Markdown + 模型/联网标注 + 未完成提示 + 流式光标）、`MessageList`（自动滚底）、`Composer`（Enter/Shift+Enter、模型下拉、联网开关、发送/停止切换、localStorage 持久化）、`ErrorBanner`（可关闭）、`lib/models.ts`（模型白名单常量）。

- [x] **Step 7: 接入 `ChatPage`**

组合 Task 11 的会话状态与 `useChat`；`onStreamFinished` 同时刷新额度与当前对话详情；错误条合并页面错误与聊天错误。

- [x] **Step 8: 运行通过**

Run: `npx vitest run`
Expected: PASS —— 实测 `47 passed`（7 个测试文件）；`tsc -b --noEmit` 0 错误；`npm run build` 成功（仅有 chunk 体积警告，来自 `rehype-highlight`，功能正常）。

**真实 SSE 端到端验证**（uvicorn + curl，真实 DeepSeek）：
- 27 个 `event: delta` 逐块返回
- 1 个 `event: done`，载荷 `{"usage": {...}, "quota": {"flash": {"used": 2, ...}, ...}}`
- 0 个 `event: error`
- 快速连发第二次 → `429 {"detail":"操作太快，请稍后再试","reason":"debounce"}`

- [x] **Step 9: 提交**

```bash
git add frontend/src
git commit -m "feat(流式输出与停止生成):step 5 - 实现 SSE 解析、流式气泡、停止生成与防抖"
```
