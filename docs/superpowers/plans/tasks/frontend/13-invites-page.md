# Task 13：邀请码页

**Files:**
- Create: `frontend/src/api/invites.ts`, `frontend/src/pages/InvitesPage.tsx`
- Modify: `frontend/src/App.tsx`
- Test: `frontend/src/pages/InvitesPage.test.tsx`

**Interfaces:**
- Consumes: `api` 实例（Task 09）
- Produces:
  - `invites.ts`：`getInvites(): Promise<Invite[]>`
    `Invite = {code: string; used_by_display_name: string | null; used_at: string | null; created_at: string}`
  - `createInvite(): Promise<{code: string}>`
  - 路由 `/invites`（Task 09 已占位）

## 全局约束

- 页面文案：标题「邀请朋友」；说明「你每天可以生成 3 个邀请码，每个只能用一次。」
- 空状态：「还没有生成过邀请码」。
- 已用：显示「已被 {昵称} 使用」；未用：显示「未使用」。
- 429（每日上限）：按钮附近显示「今日名额已用完」，**不**使用全屏错误条。
- 复制：`navigator.clipboard.writeText`；失败时降级为 `window.getSelection()` 选中该文本并提示「请手动复制」。

- [ ] **Step 1: 写失败测试 `src/pages/InvitesPage.test.tsx`**

```tsx
it("空状态文案", () => {
  // getInvites 返回 [] → 出现「还没有生成过邀请码」
});

it("生成后追加一项", async () => {
  // 点「生成邀请码」→ createInvite 返回 {code} → 列表出现该码
});

it("已用项显示昵称", () => {
  // 返回 [{code:"X", used_by_display_name:"小王", used_at:"..."}]
  // 出现「已被 小王 使用」
});

it("429 显示名额已用完", async () => {
  // createInvite 抛 ApiError {status:429} → 出现「今日名额已用完」
});
```

- [ ] **Step 2: 运行，确认失败**

Run: `npx vitest run src/pages/InvitesPage.test.tsx`
Expected: FAIL。

- [ ] **Step 3: 实现**

`getInvites` / `createInvite` 基于 `api`。页面：生成按钮（loading 时禁用）、列表项含码 + 状态 + 时间 + 复制按钮；复制成功短暂显示「已复制」。

- [ ] **Step 4: 运行通过**

Run: `npx vitest run src/pages/InvitesPage.test.tsx`
Expected: PASS。

- [ ] **Step 5: 提交**

```bash
git add frontend/src
git commit -m "feat(frontend): invites page with copy and daily limit"
```
