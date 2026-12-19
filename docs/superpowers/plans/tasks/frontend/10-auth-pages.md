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

- [ ] **Step 1: 写失败测试**

`RegisterPage.test.tsx`：

```tsx
it("提交成功后调用 setUser", async () => {
  // mock api/auth.register 返回 user
  // 填 4 个字段，点注册
  // 断言 setUser 被调用、且未报错
});

it("展示后端错误文案", async () => {
  // mock register 抛 ApiError {message:"邀请码无效或已被使用"}
  // 断言页面出现该文案
});

it("空表单时注册按钮禁用", () => { ... });
```

`LoginPage.test.tsx`：提交 `{email, password}`；错误时显示 `detail`。

- [ ] **Step 2: 运行，确认失败**

Run: `npx vitest run src/pages`
Expected: FAIL（组件不存在）。

- [ ] **Step 3: 实现**

- 两个表单用受控 `useState`；提交时 `setSubmitting(true)` 防重复。
- 成功后 `setUser(user)`（来自返回体）并 `navigate("/")`。
- 错误：`setError(e.message)`，在表单上方红字显示。
- 页脚互链：登录页「还没有账号？用邀请码注册」→ `/register`；注册页「已有账号？去登录」→ `/login`。
- 注册页在 `invite_code` 输入框下加一句说明：「邀请码可以问朋友要，每人每天能生成 3 个」。

- [ ] **Step 4: 运行通过**

Run: `npx vitest run src/pages`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add frontend/src/pages frontend/src/App.tsx
git commit -m "feat(frontend): login and register pages"
```
