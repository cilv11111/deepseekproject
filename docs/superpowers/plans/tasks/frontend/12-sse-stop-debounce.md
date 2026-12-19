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

## Review Focus 对应测试（本任务承担 5 项中的 3 项）

- SSE 半包 / 多行 data / `\r\n`
- 停止生成后停止追加并标记
- 429 两种 reason 分流
- 401 与空内容（本任务内不重复实现，但需保证不发送空内容）

- [ ] **Step 1: 写失败测试 `src/lib/sse.test.ts`**

用 `ReadableStream` 手工构造字节块：

```ts
it("拼接半包", async () => {
  // 第一块: 'event: delta\ndata: {"text":"你'
  // 第二块: '好"}\n\n'
  // 期望得到一个事件 {event:"delta", data:'{"text":"你好"}'}
});

it("支持 data 多行", ...);
it("兼容 CRLF", ...);          // "event: delta\r\ndata: {}\r\n\r\n"
it("done 后不再产出", ...);    // 后面的垃圾数据不 yield
it("error 事件保持原文", ...);
```

- [ ] **Step 2: 写失败测试 `src/hooks/useChat.test.tsx`**

mock 全局 `fetch` 返回 `new Response(stream, {status: 200, headers: {"content-type": "text/event-stream"}})`。

```tsx
it("delta 追加到气泡", ...);
it("done 后刷新额度", ...);        // 断言 getQuota 被调用
it("stop 后停止追加且标记已停止", async () => {
  // 流继续吐字时调用 stop()，断言后续 delta 未进入 UI，streaming.stopped === true
});
it("1 秒内 canSend 为 false", async () => {
  // 用 vi.useFakeTimers，发送后立即断言 false，推进 1000ms 后 true
});
it("quota 429 与 debounce 429 分流", async () => {
  // 两个 case：reason="quota" → 调 getQuota + 显示额度文案；
  //           reason="debounce" → 不调 getQuota
});
```

- [ ] **Step 3: 运行，确认失败**

Run: `npx vitest run src/lib src/hooks`
Expected: FAIL。

- [ ] **Step 4: 实现 `sse.ts`**

```ts
export async function* readSSE(body: ReadableStream<Uint8Array>) {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let idx: number;
    while ((idx = buf.indexOf("\n\n")) !== -1) {
      const block = buf.slice(0, idx);
      buf = buf.slice(idx + 2);
      let event = ""; const dataLines: string[] = [];
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      if (event) yield { event, data: dataLines.join("\n") };
      if (event === "done" || event === "error") { reader.cancel(); return; }
    }
  }
}
```

- [ ] **Step 5: 实现 `chat.ts` 与 `useChat.ts`**

`chat.ts`：

```ts
const res = await fetch(`/api/conversations/${conversationId}/messages`, {
  method: "POST", signal,
  headers: { "Content-Type": "application/json" },
  credentials: "include",
  body: JSON.stringify(payload),
});
if (!res.ok) {
  const data = await res.json().catch(() => ({}));
  throw normalizeError({ response: { status: res.status, data } });
}
if (!res.body) throw { message: "流不可用" } as ApiError;
for await (const ev of readSSE(res.body)) onEvent(ev);
```

`useChat`：`send` 先 check `canSend` 与内容非空 → 建 `AbortController` → 乐观插入用户消息与空助手气泡 → 逐事件处理（由调用方注入 `onDone` 刷新额度）→ `finally` 复位 `busy`、记录 `lastSentAt`。`stop()` 调 `abort()` 并设 `stopped=true`。`AbortError` 静默，不算错误。

- [ ] **Step 6: 实现 UI 组件**

- `MessageBubble`：`react-markdown` + `remark-gfm` + `rehype-highlight`；顶部小字 `{model}`，`webSearch` 时加 `🌐 联网`；`isComplete === false` 底部提示「已停止生成」；`streaming` 时尾部光标。
- `Composer`：文本域（Enter/Shift+Enter）、模型下拉、联网开关、发送/停止按钮；`canSend === false` 时按钮禁用并显示淡色，不弹错误。
- `MessageList`：滚动容器，自动滚到底（用户上滚后停止强滚可由构建者取舍）。
- `ErrorBanner`：顶部可关闭条。

- [ ] **Step 7: 接入 `ChatPage`**（组合 `useChat` 与 Task 11 的状态）

- [ ] **Step 8: 运行通过**

Run: `npx vitest run`
Expected: PASS。

- [ ] **Step 9: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): SSE streaming, stop generation and debounce"
```
