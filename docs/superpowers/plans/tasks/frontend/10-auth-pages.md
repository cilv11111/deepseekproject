# Task 10：登录与注册页

**Files:**
- Create: `frontend/src/pages/LoginPage.tsx`, `frontend/src/pages/RegisterPage.tsx`
- Modify: `frontend/src/App.tsx`（挂真实页面替换占位）
- Test: `frontend/src/pages/RegisterPage.test.tsx`, `frontend/src/pages/LoginPage.test.tsx`

**Interfaces:**
- Consumes: `api/auth` 的 `login` / `register`；`useAuth()` 的 `setUser`
- Produces: 两页组件，成功后 `setUser(user)` 并导航到 `/`

## 全局约束

- 注册字段名与后端一致：`email`、`password`、`display_name`、`invite_code`。
- 前端只做展示层校验：必填、邮箱格式、密码 ≥ 8；后端返回的错误文案原样显示。
- 登录失败文案统一显示后端 `detail`（后端已是「邮箱或密码不正确」）。
- 页面用 Tailwind，中文文案。
- **`ApiError` 是类型，必须 `import type { ApiError }`**：本项目的 `tsconfig` 开启了 `verbatimModuleSyntax`，值导入类型会报 `TS1484`，`npm run build` 直接失败（`vitest` 却不会报，容易漏）。
- **表单必须用 `<label>` 包住 input 且 label 文本可访问**：测试用 `getByLabelText("邮箱")` 定位，写成纯 `placeholder` 属性会找不到元素。
- **错误提示必须带 `role="alert"`**：测试按 `getByRole("alert")` 断言，也利于屏幕阅读器。

- [x] **Step 1: 写失败测试**

`RegisterPage.test.tsx`（6 个）：空表单禁用、提交成功调用 `setUser` 并传入完整 payload、展示后端错误文案、密码不足 8 位禁用、显示邀请码说明、有去登录链接。
`LoginPage.test.tsx`（4 个）：空表单禁用、提交 `{email, password}` 并 `setUser`、错误时显示 `detail`、有去注册链接。

- [x] **Step 2: 运行，确认失败**

Run: `npx vitest run src/pages`
Expected: FAIL（组件不存在）—— 实测 `10 failed`。

- [x] **Step 3: 实现**

- 两个表单用受控 `useState`；提交时 `setSubmitting(true)` 防重复。
- 成功后 `setUser(user)`（来自返回体）并 `navigate("/")`。
- 错误：`setError(e.message)`，在表单上方红字显示。
- 页脚互链：登录页「还没有账号？用邀请码注册」→ `/register`；注册页「已有账号？去登录」→ `/login`。
- 注册页在 `invite_code` 输入框下加一句说明：「邀请码可以问朋友要，每人每天能生成 3 个」。

- [x] **Step 4: 运行通过**

Run: `npx vitest run src/pages`
Expected: PASS —— 实测 `10 passed`；全量 `17 passed`；`tsc -b --noEmit` 0 错误；`npm run build` 成功。

**真实 HTTP 端到端验证**（起 uvicorn + curl，非 mock）：
- 注册 → 200，返回 `{id, email, display_name}`，响应体不含 token
- `Set-Cookie: access_token=…; HttpOnly; Max-Age=604800; Path=/; SameSite=lax` ✓
- 登录 → 200；错误密码 → 401「邮箱或密码不正确」
- 带 cookie 访问 `/api/auth/me` → 200
- 登出 → 204

- [x] **Step 5: 提交**

```bash
git add frontend/src/pages frontend/src/App.tsx
git commit -m "feat(登录注册页面):step 3 - 实现登录与注册表单、校验与错误展示"
```
