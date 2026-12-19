# CLAUDE.md

本项目是「多用户 AI 对话应用」。开发以 `docs/superpowers/` 下的文档为唯一事实来源，本文件规定**怎么执行**，文档规定**做什么**。

## 文档地图（先读再动手）

| 内容 | 文件 |
|---|---|
| 设计总览（冲突时以此为准） | `docs/superpowers/specs/2026-12-19-ai-chat-app-design.md` |
| 后端设计 | `docs/superpowers/specs/2026-12-19-ai-chat-backend-design.md` |
| 前端设计 | `docs/superpowers/specs/2026-12-19-ai-chat-frontend-design.md` |
| 计划总览 | `docs/superpowers/plans/2026-12-19-ai-chat-app.md` |
| 后端计划索引 | `docs/superpowers/plans/2026-12-19-ai-chat-backend.md` |
| 前端计划索引 | `docs/superpowers/plans/2026-12-19-ai-chat-frontend.md` |
| 任务（唯一的施工清单） | `docs/superpowers/plans/tasks/shared/00-repo-init.md`<br>`docs/superpowers/plans/tasks/backend/01…08.md`<br>`docs/superpowers/plans/tasks/frontend/09…13.md`<br>`docs/superpowers/plans/tasks/shared/14-e2e-acceptance.md` |

开工前必须读完：对应 task 文件 + 它声明的 spec 章节。不得凭记忆施工。

---

## 一、执行纪律（最高优先级）

### 1.1 严格按 tasks 目录的顺序执行

固定顺序，**不得跳过、不得并行、不得重排**：

```
00 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10 → 11 → 12 → 13 → 14
```

当前任务未获用户确认前，不得开始下一个任务。

### 1.2 以 step 为单位推进，逐条打勾

- 每个 task 文件是一个 checkbox 清单，**严格按 Step 1、Step 2……的顺序做**，不得合并、跳过或"顺手"多做不在清单里的事。
- 每完成一个 step，立刻把该 task 文件里对应的 `- [ ]` 改成 `- [x]`（用 Edit 工具改文件，不要口头声称完成）。
- 每个 step 完成即在当前 feature 分支提交一次（提交信息格式见 3.4）。
- 一个 step 的「验证」步骤必须真的跑命令看到预期输出才算完成。命令失败就修到通过，不得改写预期结果、不得删测试来"通过"。

### 1.3 每个 task 结束后必须停下来等确认

一个 task 的所有 step 打勾后，**停止施工**，向用户输出总结并等待确认。总结格式固定：

```
## Task NN 完成：<任务名>

**分支**：feature/<中文描述>
**提交**：<N> 个（<首条 hash>…<末条 hash>）
**改动文件**：<list>

### 做了什么
- <逐条对应 step，一句话>

### 验证结果
- <命令>：<实际输出摘要，如 PASS 24 passed>

### 一致性自查（见 1.4）
- spec 字段/接口核对：<一致 / 差异明细>
- 计划与 task 步骤核对：<一致 / 差异明细>
- 测试覆盖 Review Focus：<哪几条，落在哪个测试>

### 需要你确认
<仅列真正需要用户决策的点；没有就写"无">
```

然后**等待用户手动确认**。用户明确说"确认/可以/继续"之前不得：
- 合并到 dev
- 开始下一个 task
- 修改任何代码

用户提出修改时，在当前分支继续改，改完更新总结并再次等待确认。

### 1.4 每个 task 结束时的一致性核对（必做，不得省）

逐项核对并写进总结，任何偏差必须显式报告，不得沉默修正：

1. **task ↔ spec**：实现的字段名、类型、约束、接口路径、状态码、JSON 形状、文案，逐条对照该 task 声明的 spec 章节。发现矛盾时以 spec 总览为准，并**先报告再改**。
2. **step ↔ task**：task 文件里每个 step 都已执行、已打勾、已提交；没有未勾选的 step，也没有做了但未记录进 task 文件的额外改动。
3. **task ↔ 计划**：该 task 在计划索引文件（`2026-12-19-ai-chat-backend.md` / `-frontend.md`）中的清单行、依赖顺序与实际一致。
4. **测试 ↔ Review Focus**：该 task 归属的 Review Focus 条目都有对应测试，且测试真的跑过。
5. **无越界**：没有修改其他 task 归属的文件（除非该 task 的 Files 段明确写了 Modify）。

发现文档本身有错误（签名矛盾、步骤不可执行）时：**停下来报告，提出修正方案，得到用户同意后再改文档，然后才继续施工**。不得"先按我理解的做，回头再说"。

### 1.5 偏离的处理

任何与文档不符的实现都算违规。如果做到一半发现文档不可行：

1. 停止当前 step；
2. 说明卡在哪里、文档哪一句有问题；
3. 给出 2 个以内的修正方案；
4. 等用户选择后再改文档、再施工。

---

## 二、Git 工作流（严格遵循，不得直接改 main）

### 2.1 分支模型

分支名一律 `feature/<中文描述>`，描述写**这个 task 做了什么**，与任务名对应：

```
main                     ← 只接受 PR 合并，任何情况下不直接提交
└── dev                  ← 集成分支，只接受 feature 分支合并，不直接提交业务代码
    ├── feature/初始化仓库与基础配置        （Task 00）
    ├── feature/后端骨架与数据库迁移        （Task 01）
    ├── feature/邀请码服务                  （Task 02）
    ├── feature/认证与登录接口              （Task 03）
    ├── feature/每日额度限制                （Task 04）
    ├── feature/对话增删改查接口            （Task 05）
    ├── feature/流式聊天接口                （Task 06）
    ├── feature/自助邀请码接口              （Task 07）
    ├── feature/管理命令行工具              （Task 08）
    ├── feature/前端基础框架与请求封装      （Task 09）
    ├── feature/登录注册页面                （Task 10）
    ├── feature/聊天页布局与额度展示        （Task 11）
    ├── feature/流式输出与停止生成          （Task 12）
    ├── feature/邀请码页面                  （Task 13）
    └── feature/联调与验收                  （Task 14）
```

分支名不得包含空格；中文直接可用，命令里加引号即可（如 `git checkout -b "feature/邀请码服务"`）。

### 2.2 硬性规则

- **禁止**在 `main` 上 `commit`、`push`、直接改文件。main 只通过 PR 合入。
- **禁止**在 `dev` 上直接写代码；dev 只接收 feature 分支的 `merge --no-ff`。
- 每个 task 必须**从最新的 dev 新建**一个 feature 分支。
- 每个 step 完成后在当前 feature 分支 `commit`。
- task 未获用户确认前，**不得**合并到 dev。
- 获确认后才 `git checkout dev && git merge --no-ff`，合并前先确认 `git status` 干净。
- 所有 task 完成且用户确认后，才 `git push origin dev` 并向 `main` 提 PR。**推送与开 PR 都必须先得到用户明确同意。**

### 2.3 每个 task 的标准操作序列

开工：

```bash
git checkout dev
git pull --ff-only origin dev                     # 仅当已配置远程时；无远程则跳过
git checkout -b "feature/<中文描述>"              # 见 2.1 的分支名对照
```

每个 step 完成：

```bash
git add <该 step 涉及的精确文件>
git commit -m "feat(<任务名>):step <N> - <这个 step 做了什么，中文>"
```

task 结束、用户确认后：

```bash
git checkout dev
git merge --no-ff "feature/<中文描述>" -m "merge: <任务名>"
git branch -d "feature/<中文描述>"
```

全部完成后（**需用户明确同意**）：

```bash
git push origin dev
gh pr create --base main --head dev --title "..." --body "..."
```

### 2.4 提交信息

格式：`<type>(<任务名>):step <N> - <中文描述的做了什么>`

示例：

```
feat(邀请码服务):step 3 - 实现邀请码生成与原子消耗
test(每日额度限制):step 1 - 补充额度超限与跨日归零测试
chore(初始化仓库与基础配置):step 7 - 启动 mysql 与 redis 并验证健康状态
fix(流式聊天接口):step 5 - 修正流中断时未写入用量记录的问题
docs(联调与验收):step 6 - 补充启动步骤与手动验收清单
```

- type ∈ `feat` / `fix` / `test` / `chore` / `docs`
- 括号内为任务名（与分支名 `feature/` 后的中文描述一致），用于追溯归属
- `step N` 为 task 文件里该步骤的真实编号
- 冒号后直接接中文，不留空格；破折号 ` - ` 两侧各一个空格
- 描述用「做了什么」的动宾短句，一句话，不超过 30 字
- 一次提交只对应一个 step；不得把多个 step 混在一次提交里（Task 00 的 Step 2–5 合入 Step 6 是唯一例外，已在 task 文件中声明）
- 无文件产出的验证类 step 用 `git commit --allow-empty`，保持 one-step-one-commit
- 每次提交末尾追加：

```
Co-Authored-By: Claude Code <noreply@anthropic.com>
```

### 2.5 仓库初始化（Task 00 专用）

仓库目前不存在。Task 00 是**唯一**允许在 main 上做一次初始提交的时刻，且该提交只能是空仓库初始化所需的最小内容。唯一正确顺序：

```bash
git init -b main
# 写 .gitignore / docker-compose.yml / .env.example / README.md（Step 2-5，不单独提交）
git add .gitignore README.md docker-compose.yml .env.example docs/ CLAUDE.md
git commit -m "chore(初始化仓库与基础配置):step 6 - 初始化仓库与规范文档"
git branch dev
git checkout dev
git checkout -b "feature/初始化仓库与基础配置"
```

此后 task-00 的**所有剩余 step**（起服务、建测试库）都在该分支上提交，每条提交用 `chore(初始化仓库与基础配置):step <N> - <做了什么>`；无文件产出的 step 用 `git commit --allow-empty` 保留可追溯性。用户确认后 `merge --no-ff` 回 dev。换言之：main 上只有一个初始提交，之后永不直接提交。

---

## 三、技术约束（施工时不得违背）

以下取自 spec 的 Global Constraints，违反即返工：

| 项 | 约束 |
|---|---|
| 栈 | 前端 TS(Vite+React) / 后端 FastAPI / MySQL / Redis；前后端分离 |
| 端口 | 后端 8000，前端 5173，Vite 代理 `/api` → 8000 |
| 额度 | flash 80 次/天、pro 50 次/天、联网 30 次/天；三本独立账，不互相抵扣；Asia/Shanghai 自然日 |
| 邀请码 | 12 位；自助生成每人每天 3 个；单次使用 |
| 防抖 | 同一用户发消息间隔 < 1000ms → 429 `reason="debounce"` |
| 额度耗尽 | 429，`reason="quota"` |
| 认证 | JWT HS256 7 天，放 `HttpOnly` cookie `access_token`；解码算法白名单仅 `HS256` |
| 越权 | 非本人会话一律 404，不返回 403 |
| 上下文 | 最近 20 条；单条 `content` ≤ 8000 字符；空/全空白 → 422 |
| 模型 | 白名单 `deepseek-flash` / `deepseek-v4-pro`；`thinking={"type":"disabled"}`；`stream_options={"include_usage": true}` |
| SSE | 后端 `text/event-stream`，事件仅 `delta` / `done` / `error`；前端**必须** `fetch` + `ReadableStream`，不得用 axios |
| 普通请求 | axios 实例，`withCredentials: true` |
| 密钥 | `DEEPSEEK_API_KEY` 只存在后端 `.env`；不得进前端代码、构建产物、响应体、日志；`.env` 不入库 |
| 语言 | 中文界面与中文错误文案 |
| 环境 | Windows + bash；Python 用 `backend/.venv`（`. .venv/Scripts/activate`） |

---

## 四、常用验证命令

```bash
# 基础设施
docker compose up -d && docker compose ps

# 后端
cd backend
. .venv/Scripts/activate
alembic upgrade head
pytest -v
uvicorn app.main:app --reload --port 8000

# 前端
cd frontend
npm run dev
npx vitest run
npm run build
```

声称"测试通过"之前必须贴出真实输出摘要（如 `24 passed in 3.2s`）。未跑过不得声称通过。

---

## 五、红线速查

| 想法 | 事实 |
|---|---|
| "这一步很小，我顺手把下一步也做了" | 违规。一次一个 step，做完打勾、提交、继续。 |
| "用户没回，我先开始下一个 task" | 违规。必须等确认。 |
| "我在 main 上改一行就好" | 违规。任何改动都要走 feature 分支。 |
| "直接把 task 合进 dev 吧，反正都过了" | 违规。先等用户确认。 |
| "文档这里写错了，我按正确的来" | 违规。先报告，得同意后改文档。 |
| "测试好像能过，我先勾上" | 违规。必须实跑并有输出。 |
| "为了省事跳过这个验证 step" | 违规。验证 step 是完成条件。 |
| "这个 Review Focus 条目没测试也算吧" | 违规。缺测试就补，补不了就报告。 |
| "把 `.env` 一起提交了吧" | 违规。密钥文件不入库。 |
| "push 一下顺便"" | 违规。push 与开 PR 需用户明确同意。 |
