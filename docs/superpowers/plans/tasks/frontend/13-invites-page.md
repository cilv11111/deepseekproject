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
- 复制：`navigator.clipboard.writeText`；失败时提示「请手动复制」。
- **不要在页面里再调 `normalizeError(err)`**：`api` 层的响应拦截器已经把 axios 错误转成带 `status`/`code` 的 `ApiError`。`normalizeError` 只认 `err.response.status`，对已经归一化过的对象会丢掉 `status`，导致 429 判断失效。直接用 `err as { status?: number; message?: string }`。
- **状态文本要独立成元素**：`已被 {{昵称}} 使用` 与时间戳放在同一个文本节点里，`getByText("已被 小王 使用")` 会因文本被 `<span>` 切开而找不到。把状态、分隔符、时间各包一个 `<span>`。

- [x] **Step 1: 写失败测试 `src/pages/InvitesPage.test.tsx`**

实测 9 个测试：标题与说明、空状态、生成后追加、未使用显示「未使用」、已用显示昵称、429 显示名额用完且无全屏错误条、复制写剪贴板、剪贴板不可用降级、返回对话链接。

- [x] **Step 2: 运行，确认失败**

Run: `npx vitest run src/pages/InvitesPage.test.tsx`
Expected: FAIL —— 实测模块不存在。

- [x] **Step 3: 实现**

`getInvites` / `createInvite` 基于 `api`。页面：生成按钮（loading/限额时禁用）、列表项含码 + 状态 + 时间 + 复制按钮；复制成功短暂显示「已复制」；`limitReached` 后按钮禁用并在旁边显示提示。

- [x] **Step 4: 运行通过**

Run: `npx vitest run src/pages/InvitesPage.test.tsx`
Expected: PASS —— 实测 `9 passed`；全量 `56 passed`（8 个测试文件）；`tsc -b --noEmit` 0 错误；`npm run build` 成功。

**真实 HTTP 端到端验证**：
- 初始列表 `[]`
- 连续生成 3 个 → 均 200，返回 12 位码
- 第 4 个 → `429 {"detail":"今日邀请码生成次数已用完"}`
- 最终列表 3 项，按 `created_at` 倒序，字段与 `Invite` 类型一致（`used_by_display_name: null`、`used_at: null`）

- [x] **Step 5: 提交**

```bash
git add frontend/src
git commit -m "feat(邀请码页面):step 3 - 实现邀请码生成、列表、复制与每日限额提示"
```
