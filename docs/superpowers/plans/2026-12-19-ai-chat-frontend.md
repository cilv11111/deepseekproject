# 多用户 AI 对话应用 · 前端实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking。

**Goal:** 前端交付：登录/注册、对话列表与额度、SSE 流式聊天、模型切换与联网开关、停止生成、1 秒防抖、邀请码页。

**Spec:** [`../specs/2026-12-19-ai-chat-frontend-design.md`](../specs/2026-12-19-ai-chat-frontend-design.md)
**总览与后端:** [`../specs/2026-12-19-ai-chat-app-design.md`](../specs/2026-12-19-ai-chat-app-design.md) / [`2026-12-19-ai-chat-backend.md`](2026-12-19-ai-chat-backend.md)

## 任务清单

| # | 任务 | 文件 |
|---|------|------|
| 00 | 初始化仓库与基础文件（前后端共用） | [`tasks/shared/00-repo-init.md`](tasks/shared/00-repo-init.md) |
| 09 | 前端骨架、axios 客户端、路由与登录态 | [`tasks/frontend/09-scaffold.md`](tasks/frontend/09-scaffold.md) |
| 10 | 登录与注册页 | [`tasks/frontend/10-auth-pages.md`](tasks/frontend/10-auth-pages.md) |
| 11 | 聊天页外壳：对话列表与额度组件 | [`tasks/frontend/11-chat-shell.md`](tasks/frontend/11-chat-shell.md) |
| 12 | SSE 解析、停止生成与防抖 | [`tasks/frontend/12-sse-stop-debounce.md`](tasks/frontend/12-sse-stop-debounce.md) |
| 13 | 邀请码页 | [`tasks/frontend/13-invites-page.md`](tasks/frontend/13-invites-page.md) |
| 14 | 端到端联调与手动验收（前后端共用） | [`tasks/shared/14-e2e-acceptance.md`](tasks/shared/14-e2e-acceptance.md) |

**执行顺序：00 → 09 → 10 → 11 → 12 → 13。** 12 依赖 11（ChatPage 状态容器）；13 依赖 09（axios 与路由）。

## Global Constraints（每个任务文件内也各有一份）

- 技术栈固定：Vite + React 18 + TypeScript（strict）、React Router 6、Tailwind v4、axios、react-markdown + remark-gfm + rehype-highlight、Vitest。
- 普通接口一律走 axios 实例（`withCredentials: true`）；**SSE 必须用 `fetch` + `ReadableStream`**，不得改用 axios。
- 后端契约（路径、字段、JSON 形状）以 `../specs/2026-12-19-ai-chat-backend-design.md` 为准，不得自行发明字段。
- 429 响应含 `reason`：`"quota"` / `"debounce"`，两者提示文案必须区分。
- 会话/消息字段：`id, role, content, model, web_search, is_complete, created_at`。
- 额度 JSON：`{flash: {limit, used, remaining}, pro: {...}, search: {...}}`。
- SSE 事件：`delta` / `done` / `error`（`event:` + `data:` + 空行）。
- 中文界面与文案。任何密钥不得出现在前端代码或构建产物。
- 前端不读 token：cookie 是 `HttpOnly`，只依赖 `withCredentials`。

## Review Focus（前端部分）

1. **SSE 半包与多行 data**：必须按空行分块并累积缓冲；`\r\n` 兼容；`done` 后停止读取。
2. **停止生成**：`AbortController.abort()` 后停止追加、气泡标记「已停止生成」、状态回到可输入。
3. **429 分流**：`reason="quota"` 才刷新额度并提示额度耗尽；`reason="debounce"` 只轻提示。
4. **401 跳转**：拦截器里不能用 `useNavigate`；登录页自身的 401 不得触发跳转；并发 401 只处理一次。
5. **空内容**：全空白不得发出请求；前端 1 秒防抖不得让用户误以为卡死（要有明确禁用态）。

## 完成标准

- `npx vitest run` 全绿（`frontend/`）。
- `docs/manual-acceptance.md` 中前端相关项全部通过。
- 构建产物 `npm run build` 成功，且 `dist/` 中不含任何 API key 字样。
