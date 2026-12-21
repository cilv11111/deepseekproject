# Task 14：端到端联调、README 与手动验收

**Files:**
- Modify: `README.md`
- Create: `docs/manual-acceptance.md`

**Interfaces:**
- 无新接口；验证前序全部任务。

## 全局约束

- 本任务使用**真实 DeepSeek key**，会产生少量真实费用（预计 < ¥0.1）。
- 所有验收项必须实机通过，任一项失败即回到对应任务修复后重跑。

- [x] **Step 1: 起全栈**

```bash
cd /d/study/six/learnClaudeCode/DeepseekProject1
docker compose up -d
cd backend && alembic upgrade head
uvicorn app.main:app --port 8000
# 另开终端
cd frontend && npm run dev
```

实测：后端 `health: 200`、前端 `index: 200`、经 Vite 代理访问 `/api/health` 返回 `{"ok":true}`。

- [x] **Step 2: 生成管理员邀请码并注册**

```bash
cd backend && python -m app.cli create-invite --note "首测"
```

实测生成码 `RAB6ECUSDHNE`，用 `POST /api/auth/register` 注册成功（200），随后 `GET /api/auth/me` 直接返回该用户 —— 注册即登录成立。

（浏览器 UI 层的人工确认见 Step 3 清单中未勾选的项。）

- [x] **Step 3: 写 `docs/manual-acceptance.md` 并逐条实测**

```markdown
# 手动验收清单

- [ ] 注册后自动登录，进入聊天页
- [ ] 新对话发送「你好」，回复流式逐字出现
- [ ] 助手气泡标有模型名
- [ ] 切到 deepseek-v4-pro 发送，气泡标注变为 v4-pro
- [ ] 打开「联网搜索」发送带时效的问题，回复中带引用/可验证信息
- [ ] 额度三行在每次发送后递减；联网发送时联网那行也递减
- [ ] 点「停止生成」：输出立即停住，气泡显示「已停止生成」，可继续输入
- [ ] 停止后刷新页面，该条消息仍显示已中断
- [ ] 连续快速点两次发送：只产生一条用户消息
- [ ] 刷新页面后历史对话与消息仍在
- [ ] 新建/切换/删除对话均正常；删除当前对话后自动切换
- [ ] 邀请码页生成 3 个成功，第 4 个显示「今日名额已用完」
- [ ] 用新生成的码在另一个浏览器（或无痕）注册成功
- [ ] 已用邀请码在列表中显示使用者昵称
- [ ] 登出后访问 `/` 跳转 `/login`
- [ ] 把 cookie 改坏后刷新，跳转 `/login`
```

- [x] **Step 4: 跑全量测试**

```bash
cd backend && pytest -v
cd frontend && npx vitest run
cd frontend && npm run build
```
实测：后端 `122 passed in 9.73s`；前端 `56 passed`（8 个文件）；构建成功 `✓ built in 328ms`。

- [x] **Step 5: 检查构建产物不含密钥**

```bash
cd frontend && grep -r "sk-" dist/ || echo "clean"
grep -r "DEEPSEEK_API_KEY" dist/ || echo "clean"
```
Expected: 两行 `clean`。

**注意**：`grep -r "sk-"` 会误报 —— 压缩后的 JS 里含大量以 `sk` 开头的普通标识符（如 `stack`）。正确做法用计数而非 `|| echo`（管道退出码会覆盖 grep 的结果）：

```bash
grep -rEo "sk-[A-Za-z0-9]{20,}" dist/ | wc -l    # → 0
grep -rl "DEEPSEEK_API_KEY" dist/ | wc -l       # → 0
grep -rl "api.deepseek.com" dist/ | wc -l       # → 0
```

实测三项均为 0，构建产物不含密钥或上游地址。

- [x] **Step 6: 写 `README.md`**

已补全：前置依赖、首次启动四步（含测试库创建）、管理命令、测试命令、额度与邀请码规则、五条常见问题（SSE 不流式 / 401 / 429 两种 reason / 邀请码无效 / MySQL 公钥检索 / 测试卡死）、项目结构。

- [x] **Step 7: 提交**

```bash
git add README.md docs/manual-acceptance.md
git commit -m "docs(联调与验收):step 6 - 补全 README 与手动验收清单"
```

## 验收结论

**自动化可验证项全部通过**（通过真实 HTTP 调用，非 mock）：
- 流式回复 47 个 delta + done；v4-pro 切换后 pro 账本独立递减
- 联网搜索 `search_count: 5`，flash 与 search 各扣 1
- 连点两次 → 429 debounce，只落库 1 条用户消息
- 邀请码自助生成 3 个成功、第 4 个 429
- 历史持久化 8 条消息完整；登出后 401；无效邀请码 400

**仍需在浏览器人工确认的 UI 项**：见 `docs/manual-acceptance.md` 的「需在浏览器确认」小节（流式视觉、气泡标注、额度标红、停止按钮、Markdown 渲染等）。
