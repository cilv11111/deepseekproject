# 多用户 AI 对话应用 · 前端设计

日期：2026-12-19
状态：已批准（2026-12-19）
总览：`2026-12-19-ai-chat-app-design.md`

## 一、职责边界

前端负责：登录/注册页、聊天界面、对话列表、模型切换与联网开关、流式渲染、额度展示、错误提示。

前端**不负责**：额度判定、鉴权校验、模型调用。所有规则以后端为准，前端只做展示与轻量校验（如密码长度、必填项），不能视为安全边界。

前端**绝不**持有 DeepSeek API Key，也不直接请求 `api.deepseek.com`。所有请求只打 `/api/*`。

## 二、技术选型

- Vite + React 18 + TypeScript（strict）
- React Router v6（`/login`、`/register`、`/`、`/invites`）
- **HTTP 客户端：axios**（统一实例、拦截器、`withCredentials: true`）
- SSE 流式请求：**保留原生 `fetch` + `ReadableStream`**（axios 浏览器端用 XHR，无法拿到可增量读取的流；见第六节）
- Tailwind CSS v4（`@tailwindcss/vite`，无 `tailwind.config.js`）
- `react-markdown` + `remark-gfm` + `rehype-highlight`（代码高亮）
- `date-fns` 仅用于相对时间（可选）
- 测试：Vitest + React Testing Library
- 不引入状态管理库（React Context 足够）；不引入 UI 组件库（Tailwind 手写）

## 三、目录结构

```
frontend/
  src/
    main.tsx
    App.tsx                # 路由与 AuthProvider
    api/
      client.ts            # axios 实例：baseURL、withCredentials、401 拦截、错误归一化
      auth.ts              # login / register / logout / me
      conversations.ts     # 列表 / 详情 / 新建 / 删除
      chat.ts              # SSE 发送（fetch + ReadableStream，不走 axios）
      quota.ts             # 今日额度
      invites.ts           # 我的邀请码：列表 / 生成
    components/
      ChatLayout.tsx       # 左侧栏 + 主区
      Sidebar.tsx          # 对话列表、新建、删除
      QuotaWidget.tsx      # 三行额度
      MessageList.tsx
      MessageBubble.tsx    # Markdown 渲染、模型/联网标注
      Composer.tsx         # 输入框 + 模型选择 + 联网开关 + 发送
      ErrorBanner.tsx
    pages/
      LoginPage.tsx
      RegisterPage.tsx
      ChatPage.tsx
      InvitesPage.tsx
    hooks/
      useChat.ts           # 发送、流式状态、乐观更新
    lib/
      sse.ts               # ReadableStream → SSE 事件解析
      markdown.ts          # 高亮配置
    styles.css
  index.html
  vite.config.ts           # /api → localhost:8000 代理
  package.json
  tsconfig.json
```

## 四、与后端契约（前端必须按此实现）

### 认证
- `POST /api/auth/register` `{email, password, display_name, invite_code}` → 成功后 cookie 已下发，返回 `{id, email, display_name, expires_at}`
- `POST /api/auth/login` `{email, password}` → 同上
- `POST /api/auth/logout` → 清 cookie
- `GET /api/auth/me` → `{id, email, display_name}`；401 表示未登录

- Cookie 为 `HttpOnly`，前端**读不到** token，也不需要读：axios 实例设 `withCredentials: true`（同源部署下默认就会带 cookie，但显式写上，跨子域时也需要）。
- 401 统一处理：在 axios 响应拦截器里清本地状态 → 跳 `/login`。

### 对话
```
GET    /api/conversations                 → [{id, title, updated_at}]
POST   /api/conversations                 → {id, title}
GET    /api/conversations/{id}            → {id, title, messages:[{id, role, content, model, web_search, is_complete, created_at}]}
DELETE /api/conversations/{id}            → 204
POST   /api/conversations/{id}/messages   {content, model, web_search} → text/event-stream
```

### 额度
`GET /api/quota` →
```json
{
  "flash":  {"limit": 80, "used": 12, "remaining": 68},
  "pro":    {"limit": 50, "used": 3,  "remaining": 47},
  "search": {"limit": 30, "used": 0,  "remaining": 30}
}
```

### 邀请码
```
GET  /api/invites   → [{code, used_by_display_name | null, used_at, created_at}]
POST /api/invites   → {code}
```

### 429 响应形状
```json
{ "detail": "...", "reason": "quota" }
{ "detail": "操作太快，请稍后再试", "reason": "debounce" }
```

### SSE 事件
```
event: delta   data: {"text": "..."}
event: done    data: {"usage": {...}, "quota": {三本账}}   // 收到后刷新额度
event: error   data: {"message": "中文文案"}
```
非流式错误（400/401/404/429/422）是普通 JSON `{"detail": "..."}`，注意：**429 发生在 SSE 开始前**，前端会先看到 `text/event-stream` 之外的 JSON —— 解析时要先按 `response.ok` 与 `content-type` 分支。

## 五、页面与交互

### `/invites` 邀请码页（登录后可达）
- 入口：侧栏底部「邀请朋友」链接；或侧栏额度组件下方。
- 内容：
  - 顶部一句说明：「你有 N 个邀请名额（每天 3 个），每邀请 1 人，对方就能注册使用」。
  - 「生成邀请码」按钮；今日已用完时按钮禁用并显示「今日名额已用完」。
  - 已生成的邀请码列表：码本身（可一键复制）、状态（未使用 / 已被 昵称 使用）、生成时间。
  - 空状态：「还没有生成过邀请码」。
- API：`GET /api/invites`、`POST /api/invites`（见后端文档）。
- 429（每日上限）→ 按钮旁显示提示，不弹全屏错误。
- 复制用 `navigator.clipboard.writeText`，失败时降级为选中文本。

### `/login`
- 邮箱、密码、登录按钮、错误提示、「去注册」。
- 错误统一显示「邮箱或密码不正确」时不在前端区分原因（后端就是统一文案）。

### `/register`
- 邮箱、昵称、密码、邀请码、注册按钮、错误提示、「去登录」。
- 邀请码字段命名 `invite_code`；前端只校验非空。

### `/` 聊天页
**布局**
```
┌──────────────────────┬──────────────────────────────────┐
│ 新建对话             │  会话标题                        │
│ ─────────────        │ ┌──────────────────────────────┐ │
│ 今日额度             │ │ 消息区（可滚动）              │ │
│  Flash  68/80        │ │                              │ │
│  V4-Pro 47/50        │ │                              │ │
│  联网   30/30        │ │                              │ │
│ ─────────────        │ └──────────────────────────────┘ │
│ 对话 A               │ ┌──────────────────────────────┐ │
│ 对话 B               │ │ [Flash ▾] [联网 ●]            │ │
│ ...                  │ │ 输入框                  [发送]│ │
└──────────────────────┴──────────────────────────────────┘
```

**左侧栏**
- 「新建」按钮 → `POST /api/conversations` → 选中并聚焦输入框。
- 列表按 `updated_at` 倒序，当前选中的高亮。
- 项 hover 出现删除按钮 → 确认后 `DELETE`；若删的是当前会话，自动选下一个或清空主区。
- 额度组件三行：`Flash x/limit`、`V4-Pro x/limit`、`联网 x/limit`。剩余为 0 的那行标红。

**消息区**
- 用户消息右气泡，助手左气泡。
- 助手气泡使用 `react-markdown` + `remark-gfm` 渲染，代码块有高亮与复制按钮（复制可选）。
- 助手气泡顶部小字标注：`deepseek-flash` 或 `deepseek-v4-pro`；开联网时加「🌐 联网」标记。
- 流式中：最后一条助手消息内容持续追加，尾部显示闪烁光标。
- `is_complete=0` 的消息底部显示「生成中断」小字提示。
- 自动滚动到底部；用户手动上滚过则不再强制（可选，构建者定）。

**输入区（Composer）**
- 多行输入；**Enter 发送，Shift+Enter 换行**。
- 模型选择下拉：`deepseek-flash`（默认）/ `deepseek-v4-pro`；选择持久化到 `localStorage` 键 `preferred-model`。
- 联网开关（默认关），持久化键 `web-search-enabled`。
- 空内容不发送。
- **发送中：发送按钮变为「停止」，必须实现**。点击后：
  1. 调用 `AbortController.abort()` 中断 `fetch` 流；
  2. 立即停止追加 delta，把当前气泡固定为已收到的内容，标注「已停止生成」；
  3. 不发请求、不等后端 —— 后端会收到断开并持久化已生成部分（`is_complete=0`）；
  4. 状态回到可输入；用户可直接发下一条。
- **1 秒防抖**：前端也要挡一道（后端是最终防线，前端是体验）：发送后置 `canSend=false`，1 秒后恢复，防止连点与回车连发。与后端 429 `reason="debounce"` 保持一致 —— 但因为前端已拦，正常情况下用户看不到这个错误。
- 429 处理按 `reason` 区分（响应体 `{detail, reason}`）：
  - `reason="quota"` → 提示哪本额度用完 + 刷新额度组件
  - `reason="debounce"` → 轻提示「操作太快了」，不刷新额度

**错误处理**
- 消息区顶部 `ErrorBanner`，可关闭；显示后端 `detail` 或网络错误文案。
- 429 时额外提示「今日额度已用完」并刷新额度组件。

## 六、axios 封装（`api/client.ts`）

非流式请求全部走 axios；SSE 单独走 `fetch`（见第七节）。

```ts
// api/client.ts
import axios from "axios";

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE ?? "",
  withCredentials: true,
  timeout: 15000,          // 普通接口超时；SSE 不走这里
  headers: { "Content-Type": "application/json" },
});

// 请求拦截器：目前无需注入 token（cookie 自动携带）。
// 若将来改成 Bearer 头或加 X-Request-Id，在此处加。
api.interceptors.request.use((config) => config);

// 响应拦截器：错误归一化 + 401 统一跳登录
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      // 清全局登录态并跳 /login（避免在拦截器里直接强依赖 router，
      // 用 authStore.reset() + window.location 或 Router 的 navigate 回调注入）
      onUnauthorized();
    }
    throw normalizeError(err);   // 统一抛出 { message: string, status?: number }
  },
);
```

错误归一化规则（所有 API 模块都按这个形状抛出）：
```ts
interface ApiError { message: string; status?: number; code?: "UNAUTHORIZED" | "QUOTA" | "NETWORK" | "UNKNOWN" }
```
- 有 `err.response.data.detail`（字符串）→ `message = detail`
- 429 → `code = "QUOTA"`，前端据此刷新额度并提示
- 无响应（超时/断网）→ `code = "NETWORK"`，`message = "网络连接失败，请稍后重试"`
- 其余 → `code = "UNKNOWN"`

各 API 模块只做类型化封装，不重复处理错误：

```ts
// api/conversations.ts
export const listConversations = () =>
  api.get<ConversationSummary[]>("/api/conversations").then(r => r.data);

export const getConversation = (id: number) =>
  api.get<ConversationDetail>(`/api/conversations/${id}`).then(r => r.data);

export const createConversation = () =>
  api.post<ConversationSummary>("/api/conversations").then(r => r.data);

export const deleteConversation = (id: number) =>
  api.delete(`/api/conversations/${id}`);
```

拦截器陷阱（必须避免）：
- **不要在拦截器里直接用 `useNavigate`** —— 它只能在组件内调用。做法：`AuthContext` 挂载时把 `navigate` 或 `logout` 回调注册给 `client.ts` 模块级变量（`setUnauthorizedHandler`）。
- 登录页本身的 401（密码错误）**不应**触发跳转。做法：登录请求单独用裸 `axios` 或标记 `config.skipAuthRedirect = true`，拦截器里判断后跳过。
- 401 跳转要防止重复触发（并发 401 时只执行一次，用一个布尔标志）。

## 七、SSE 解析（核心实现）

**为什么不用 axios**：axios 在浏览器端基于 XHR，`responseType: "stream"` 不被支持；即使拿到 `response.data` 也是整段文本，没有增量。SSE 必须用 `fetch` + `ReadableStream`（`EventSource` 不支持 POST、不能自定义 header，也不能带 body）：

```ts
async function* readSSE(res: Response): AsyncGenerator<{event: string, data: string}> {
  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    // 按空行切分事件块；事件块内按行解析 event: / data:
    ...
  }
}
```

要点：
- 事件块以空行分隔，`event:` 与 `data:` 都可能多行（`data:` 多行拼接成一行再 `JSON.parse`）。
- 不要按 `\n` 一次性解析整段，必须累积缓冲，防止半包。
- `done` 事件后停止读取并触发额度刷新。
- `error` 事件 → 展示文案、把当前流式气泡标记为中断。
- `fetch` 的 `AbortError` 不算错误，静默收尾。

## 八、状态管理

- `AuthProvider`：启动时 `GET /api/auth/me`，成功则已登录，401 则未登录（跳 `/login`）。保存 `user`。
- `ChatPage` 内本地 state：`conversations`、`currentId`、`messages`、`streaming`（{active, text}）、`error`。
- 额度：每次进入页面、每次 `done`、每次 429 后调用 `GET /api/quota`。
- 乐观更新：发送时立刻把用户消息加入列表；助手气泡先建空再追加 delta。`done` 后用服务端返回的 id 对齐（或重新拉取会话详情，简单起见推荐「done 后重拉当前会话」）。
- 不做全局缓存与 SWR 之类库。

## 九、样式

- Tailwind v4：`@import "tailwindcss";` 于 `styles.css`，Vite 插件接入。
- 深色为主的中性色板（`zinc` 系），助手气泡用浅色卡片、代码块用等宽字体。
- 响应式：窄屏（<768px）侧栏折叠为顶部抽屉（可简化：侧栏收起按钮）。
- 中文界面；系统字体栈 `-apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif`。

## 十、开发与部署

- `npm install` → `npm run dev`（5173，`vite.config.ts` 里 `/api` 代理到 `http://localhost:8000`）。
- `npm run build` 产出静态文件，生产由 Nginx 托管并反代 `/api`，同域。
- 环境变量仅需要 `VITE_API_BASE`（默认空 → 同源 `/api`）。

## 十一、测试

- `lib/sse.ts`：多块拼接、半包、多行 `data`、`done` 终止、`error` 抛出（纯函数测试，无 DOM）。
- `QuotaWidget`：渲染三行、剩余 0 标红。
- `MessageBubble`：Markdown/代码块渲染、模型标注、`is_complete=0` 提示。
- `Sidebar`：列表渲染、选中态、删除按钮触发回调。
- 至少一条集成测试：mock `fetch` 返回一段 SSE，断言消息流式追加到 UI。
- 停止生成：mock SSE 吐 3 块后调用 abort，断言 UI 停止追加、气泡显示「已停止生成」、状态回到可输入。
- 防抖：发送后 1 秒内按钮不可点，1 秒后恢复。

## 十二、交给构建者的自由

- 组件拆分粒度、是否加复制按钮、是否做自动滚动锁定。
- 发送时乐观更新 vs `done` 后重拉（两者都可，推荐重拉以保证 id 一致）。
- axios 拦截器里 401 处理的具体注入方式（模块级回调 vs 事件总线，两者都可）。
- 侧栏移动端折叠方式。
- 主题色具体取值、图标使用（可用内联 SVG，不引图标库）。
- 「停止生成」按钮的图标与位置（输入框内、发送按钮位置互换）。
- 邀请码页与聊天页的导航形态（侧栏链接 vs 独立顶部菜单）。
- 对话列表空状态文案。
