# Task 09：前端骨架、axios 客户端、路由与登录态

**Files:**
- Create: `frontend/`（Vite 模板）、`frontend/vite.config.ts`、`frontend/src/styles.css`、`frontend/src/test-setup.ts`、`frontend/src/api/client.ts`、`frontend/src/api/auth.ts`、`frontend/src/auth/AuthContext.tsx`、`frontend/src/App.tsx`、`frontend/src/main.tsx`
- Test: `frontend/src/api/client.test.ts`

**Interfaces:**
- Consumes: Task 00 的目录；后端 `/api/auth/*`
- Produces:
  - `client.ts`：`api`（axios 实例）、`setUnauthorizedHandler(fn: () => void)`、类型 `ApiError`（`{message: string; status?: number; code?: "UNAUTHORIZED" | "QUOTA" | "NETWORK" | "UNKNOWN"}`）、`normalizeError(err): ApiError`
  - `auth.ts`：`login(email, password)`、`register({email, password, display_name, invite_code})`、`logout()`、`me()`，全部返回 `User`
  - `AuthContext.tsx`：`AuthProvider`、`useAuth()` → `{user, loading, setUser}`
  - `App.tsx`：`/login`、`/register` 公开；`/`、`/invites` 需登录

## 全局约束

- TypeScript strict 模式；不使用 `any`。
- 所有普通请求走 `api` 实例，`withCredentials: true`。
- 拦截器中**不得**直接调用 `useNavigate`；用模块级回调。
- 登录请求必须跳过 401 跳转。
- 401 并发时只触发一次处理。
- Tailwind v4：`@import "tailwindcss";` + `@tailwindcss/vite` 插件。
- **实际版本高于计划**（Vite 模板在 2026-12 已是新版）：React 19、React Router 7、Vite 8、TypeScript 7、Vitest 5。`react-router-dom` v7 仍导出 `Routes`/`Route`/`Navigate`/`BrowserRouter`，用法与 v6 一致；如遇 API 差异以实际版本为准。
- **`normalizeError` 还要处理 401 与 422**：401 → `code="UNAUTHORIZED"`；422 的 `detail` 是 Pydantic 校验错误数组，需取第一条 `msg`，不能直接当字符串用。

- [x] **Step 1: 建项目与装依赖**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install axios react-router-dom react-markdown remark-gfm rehype-highlight
npm install -D tailwindcss @tailwindcss/vite vitest @testing-library/react @testing-library/jest-dom jsdom @testing-library/user-event
```

实测安装了 React 19.3、Router 7.18、Vite 8.4、Vitest 5.1。另删除模板自带的 `README.md`、`.oxlintrc.json`、`public/icons.svg`、`src/App.css`、`src/index.css`、`src/assets/`，并去掉 `package.json` 里的 `lint` 脚本与 `oxlint` 依赖。

- [x] **Step 2: 改 `vite.config.ts`**

```ts
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: { "/api": "http://localhost:8000" } },
  test: { environment: "jsdom", setupFiles: ["./src/test-setup.ts"], globals: true },
});
```

`src/styles.css` 首行 `@import "tailwindcss";`；`src/test-setup.ts` 引入 `@testing-library/jest-dom/vitest`；`package.json` 加 `"test": "vitest run"`。

- [x] **Step 3: 写失败测试 `src/api/client.test.ts`**

```ts
import { describe, expect, it } from "vitest";
import { normalizeError } from "./client";

describe("normalizeError", () => {
  it("uses backend detail", () => {
    const e = normalizeError({ response: { status: 400, data: { detail: "邀请码无效或已被使用" } } });
    expect(e.message).toBe("邀请码无效或已被使用");
    expect(e.status).toBe(400);
  });

  it("marks 429 quota (default) and preserves reason", () => {
    const e = normalizeError({ response: { status: 429, data: { detail: "额度已用完", reason: "quota" } } });
    expect(e.status).toBe(429);
    expect(e.code).toBe("QUOTA");
    expect(e.message).toBe("额度已用完");
  });

  it("marks network when no response", () => {
    const e = normalizeError({ request: {} });
    expect(e.code).toBe("NETWORK");
    expect(e.message).toBe("网络连接失败，请稍后重试");
  });
});
```

- [x] **Step 4: 运行，确认失败**

Run: `npx vitest run src/api/client.test.ts`
Expected: FAIL（`normalizeError` 未定义）—— 实测模块解析失败。

- [x] **Step 5: 实现 `client.ts` 与 `auth.ts`**

`client.ts` 要点：

```ts
export const api = axios.create({ baseURL: "", withCredentials: true, timeout: 15000 });
let unauthorizedHandler: () => void = () => {};
export function setUnauthorizedHandler(fn: () => void) { unauthorizedHandler = fn; }

let redirecting = false;
api.interceptors.response.use(
  (r) => r,
  (err) => {
    const skip = err.config?.headers?.["X-Skip-Auth-Redirect"] === "1";
    if (err.response?.status === 401 && !skip && !redirecting) {
      redirecting = true;
      unauthorizedHandler();
      setTimeout(() => { redirecting = false; }, 1000);
    }
    return Promise.reject(normalizeError(err));
  },
);
```

`normalizeError` 优先级：`response.data.detail`（字符串）→ 存在则用它；`429` → `code="QUOTA"`；`request` 存在但无 `response` → `code="NETWORK"` + 固定文案；其余 `UNKNOWN` + `err.message`。

`auth.ts`：`login` / `register` / `logout` / `me` 用 `api`；`login` 与 `register` 传 `{ headers: { "X-Skip-Auth-Redirect": "1" } }`。类型 `User = {id: number; email: string; display_name: string}`。

- [x] **Step 6: 实现 `AuthContext` 与 `App`**

- `AuthProvider`：`useEffect` 调 `me()`；`me` 抛 401 则 `setUser(null)`；`loading` 期间不渲染受保护页。
- 挂载时 `setUnauthorizedHandler(() => setUser(null))`。
- `ProtectedRoute`：`loading` → 简单加载态；`!user` → `<Navigate to="/login" replace />`。
- 路由：`/login`、`/register`、`/`（ChatPage 占位）、`/invites`（占位）。

- [x] **Step 7: 运行通过**

Run: `npx vitest run src/api/client.test.ts`
Expected: PASS —— 实测 `7 passed`（计划 3 个 + 401、debounce reason、未知错误兜底、422 数组 detail）。

另需验证构建与代理：
- `npx tsc -b --noEmit` → 0 错误
- `npm run build` → 成功，产物 CSS 中含 `text-zinc-400`（证明 Tailwind 生效）
- 起后端 + `npm run dev`，`curl localhost:5173/api/health` → `{"ok":true}`（证明 Vite 代理可用）

- [x] **Step 8: 提交**

```bash
git add -A frontend
git commit -m "feat(前端基础框架与请求封装):step 5 - 搭建 Vite/React 骨架、axios 封装与登录态路由"
```
