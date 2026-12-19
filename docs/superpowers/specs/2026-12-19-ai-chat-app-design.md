# 多用户 AI 对话应用 · 设计文档

日期：2026-12-19
状态：已批准（2026-12-19）

> 本文是总览。前后端各自的详细设计见：
> - 后端：[2026-12-19-ai-chat-backend-design.md](2026-12-19-ai-chat-backend-design.md)
> - 前端：[2026-12-19-ai-chat-frontend-design.md](2026-12-19-ai-chat-frontend-design.md)
>
> 三份文档冲突时，以本总览的「目标 / 反目标 / 契约」为准，两份分册只展开实现细节。

## 一、意图与为什么

做一个可以真实使用的多用户 AI 对话产品：用户注册、登录，进入聊天界面，与 DeepSeek 模型对话，回复逐字流式出现，历史对话保存在自己的账号下，彼此不可见。

第一使用者是作者本人，之后开放给认识的朋友/同学（邀请制，小圈子）。产品性质的定位是「能用起来的产品，同时完整走一遍 AI 应用的全链路」。

成功的定义：
- 朋友拿到邀请码后，不用看说明书就能注册、登录、开始聊天。
- 聊天响应是流式的，读起来不卡顿；刷新页面历史还在。
- 每人每天有可见的额度上限，超出时给出明确提示；运营者（作者）能知道每个用户的真实 token 消耗。

## 二、目标 / 非目标 / 反目标

### 目标（V1 必须做到）
1. 邮箱 + 密码注册，注册必须填邀请码；登录、登出（JWT）。
2. 登录后看到自己的对话列表，可新建对话、删除对话、进入历史对话。
3. 发消息 → 流式返回模型回复 → 双方消息落库。
4. 可在 `deepseek-flash` 与 `deepseek-v4-pro` 之间切换模型（每条消息可换）。
5. 可为单条消息开启联网搜索（DeepSeek 内置 `deepseek_web_search` / `deepseek_read_url` 工具）。
6. 每人每日额度，按用途分别计：`deepseek-flash` 80 次、`deepseek-v4-pro` 50 次、联网搜索 30 次；前端分别显示今日剩余。
7. Markdown 渲染（含代码高亮）。
8. 邀请码：管理员 CLI 可生成；**已登录用户也可在网页自助生成**（每人每天 3 个），单次使用。
9. 记录每次请求的模型、token 用量与搜索次数，供运营者查看成本。
10. 前端提供「停止生成」按钮；同一用户发消息有 1 秒防抖（前后端各一道）。

### 非目标（V1 不做，但结构上留出余地）
- 开放注册（无邀请码即可注册）、付费/充值。
- 邀请码转让/公开分享页（V1 只有生成与列表，不做邀请链接落地页）。
- 思考模式开关（思考 token 计入输出成本；V1 显式关闭）。
- 文件/图片上传（图像理解随模型能力后续开）。
- 团队/共享对话、对话导出、对话搜索。
- 第三方登录（GitHub/Google）、邮箱验证。
- 管理后台网页（用命令行代替）。
- 刷新令牌/记住多设备（单枚 JWT，见认证一节）。

### 反目标（即使能跑也算失败的情况）
- 用户能在前端或抓包后为所欲为地绕过额度。
- 别人的对话内容能被任何其他用户读取（哪怕改 URL 里的 id）。
- 前端把 API Key 暴露到浏览器；任何密钥都不能出现在前端代码或响应里。
- 为了「以后可能的扩展」把 V1 做成空壳抽象层，导致一页代码写三天。

## 三、约束

- 技术栈由用户确定：前端 TypeScript；后端 Python FastAPI + MySQL + Redis；前后端分离。
- 模型服务：DeepSeek API（OpenAI 兼容 `/chat/completions`），key 已具备。
- 运行环境：Windows 开发；开发期用 Docker 跑 MySQL 与 Redis；生产部署方式 V1 提供 docker-compose，具体服务器由用户决定。
- 单人开发，优先可维护、可演示、可交付。
- 中文界面。

## 四、考虑的方案与选择

### 方案 A：Next.js 全栈单项目
前后端合在一处，流式返回和额度检查都在同一进程，部署最简单。**不采用**：用户明确要求前后端分离与 Python 后端。

### 方案 B：Vite + React/TS 前端 / FastAPI 后端 / MySQL + Redis（采用）
职责清晰，前后端各自可独立部署与测试；Redis 天然适合会话与额度计数这类高频计数；MySQL 适合关系型的历史数据。代价是双进程、跨域与登录态需要自己接线 —— 开发期用 Vite proxy 做成同源，认证用 httpOnly cookie + Redis 会话解决。

### 方案 C：托管后端（Supabase/Firebase）
起步快，但数据与业务规则都在第三方，和用户指定的 MySQL + Redis 栈不符。**不采用**。

### 方案 D（在同一前端栈内的另一条路）：纯客户端直连 DeepSeek
浏览器直接调 DeepSeek API，后端只存历史。**不采用**：API Key 会暴露给用户，额度无法真正控制，与「多用户产品」直接冲突。

**选择：B。**

## 五、总体结构

```
DeepseekProject1/
├── frontend/            # Vite + React + TS
├── backend/             # FastAPI
├── docs/superpowers/specs/
├── docker-compose.yml   # mysql + redis（开发用；生产可加 backend/frontend）
└── README.md
```

### 技术选型明细
- 前端：Vite、React 18、TypeScript、React Router；样式使用 Tailwind CSS v4（`@tailwindcss/vite` 插件，零配置文件）；Markdown 用 `react-markdown` + `remark-gfm` + `rehype-highlight`。
- 后端：FastAPI、SQLAlchemy 2.0（async，`asyncmy` 驱动）、Alembic（迁移）、Pydantic v2、`argon2-cffi`（密码哈希）、`redis`（异步客户端 `redis.asyncio`）、`openai` Python SDK（指向 `https://api.deepseek.com`，用于流式对话）、`httpx`、`pytest` + `pytest-asyncio`。
- 配置：`pydantic-settings` 读 `.env`。

## 六、数据模型（MySQL）

```
users
  id            BIGINT PK AUTO_INCREMENT
  email         VARCHAR(255) UNIQUE NOT NULL（存小写）
  password_hash VARCHAR(255) NOT NULL
  display_name  VARCHAR(60) NOT NULL
  created_at    DATETIME NOT NULL

invite_codes
  code          VARCHAR(32) PK          -- 随机生成，如 "FD-8K2M-QX7A"
  note          VARCHAR(100) NULL       -- 给谁用的备注
  used_by       BIGINT NULL FK users.id
  used_at       DATETIME NULL
  created_at    DATETIME NOT NULL

conversations
  id            BIGINT PK AUTO_INCREMENT
  user_id       BIGINT FK users.id NOT NULL
  title         VARCHAR(100) NOT NULL   -- 取首条用户消息前 30 字
  created_at    DATETIME NOT NULL
  updated_at    DATETIME NOT NULL       -- 每次新消息更新，列表按此排序

messages
  id            BIGINT PK AUTO_INCREMENT
  conversation_id BIGINT FK conversations.id NOT NULL
  role          ENUM('user','assistant') NOT NULL
  content       MEDIUMTEXT NOT NULL
  model         VARCHAR(40) NULL       -- 仅 assistant：deepseek-flash / deepseek-v4-pro
  web_search    TINYINT(1) NOT NULL DEFAULT 0  -- 仅 user：本条是否开启联网
  token_count   INT NULL                -- 仅 assistant：输出 token；拿不到 usage 时为 NULL
  is_complete   TINYINT(1) NOT NULL DEFAULT 1  -- assistant：流中断时置 0
  created_at    DATETIME NOT NULL
  INDEX (conversation_id, id)

usage_events                     -- 每次模型请求一行，运营者看成本用，不对外
  id            BIGINT PK AUTO_INCREMENT
  user_id       BIGINT FK users.id
  day           DATE                    -- Asia/Shanghai 自然日
  model         VARCHAR(40) NOT NULL
  prompt_tokens INT NULL
  completion_tokens INT NULL
  search_count  INT NOT NULL DEFAULT 0  -- usage.server_tool_use.tool_search 计费次数
  created_at    DATETIME NOT NULL
  INDEX (user_id, day)
```

迁移用 Alembic。所有表 `utf8mb4`。删除对话为硬删除（级联删 messages）。

## 七、认证与会话

- 注册：`email` + `password` + `display_name` + `invite_code`。
  - 邮箱统一小写、唯一；密码最少 8 位（后端校验）。
  - 邀请码在一个事务里原子消耗：`SELECT ... FOR UPDATE` 校验 `used_by IS NULL`，成功后写入 `used_by/used_at` 并创建用户；重复使用/不存在 → 400「邀请码无效或已被使用」。
  - 密码用 argon2id 哈希。
- 登录：校验邮箱密码，成功后签发 JWT（HS256，`sub=user_id`，`exp=7 天`，`iat`，`jti` 随机；密钥 `JWT_SECRET`）。通过 `Set-Cookie: access_token=<jwt>; HttpOnly; SameSite=Lax; Path=/; Max-Age=604800` 下发（生产加 `Secure`）。接口响应体同样返回 `{user, expires_at}`（不含 token），供前端展示。
- 鉴权：受保护请求从 cookie 读取并校验 JWT（签名、过期、`sub` 存在）；失效 → 401。不依赖 Redis 做会话存储，JWT 无状态。
- 登出：清 cookie 即可（JWT 无状态，不维护黑名单）。代价：已签发的 token 在 7 天内理论有效，V1 接受；若需「强制下线」再引入 Redis 黑名单（非目标）。
- 密码错误与邮箱不存在返回同一句提示与同一状态码，避免账号枚举。
- 防 CSRF：`SameSite=Lax` 已阻断跨站 POST；后端**额外校验 `Origin`**（开发 `http://localhost:5173`，生产为 `APP_ORIGIN` 配置）。所有非 GET 方法（POST/PUT/PATCH/DELETE，含 SSE 的 POST）都校验；缺失或不匹配一律 403。
- CORS：开发（Vite proxy）与生产（Nginx 同域反代 `/api`）都是同源，因此**后端不启用 CORS 中间件**，Origin 白名单就是唯一来源防线。若将来改成跨域部署，需同时改 CORS 配置与 Nginx，属于新需求，不在 V1 内。

## 八、额度（Redis）

三本独立账，按「用途」计，互不抵扣：
- `flash`：用 `deepseek-flash` 发一条消息，扣 1 次，上限 80 次/天。
- `pro`：用 `deepseek-v4-pro` 发一条消息，扣 1 次，上限 50 次/天。
- `search`：这条消息开启联网搜索，额外扣 1 次，上限 30 次/天（与上面两本独立：开联网的 pro 消息会同时扣 `pro` 和 `search` 各 1 次）。

计数键（以 Asia/Shanghai 计算日期，TTL 到当日结束）：
```
quota:{user_id}:{YYYY-MM-DD}:flash
quota:{user_id}:{YYYY-MM-DD}:pro
quota:{user_id}:{YYYY-MM-DD}:search
```

扣减用一段 Redis Lua 脚本原子完成：先 `INCR` 本次需要的所有计数器（`model` 对应的那本，若开联网再加 `search` 那本），任一超过上限则把本次已 `INCR` 的全部 `DECR` 回滚，返回失败；否则返回三本账的最新值。超限时后端返回 429，`detail` 说明是哪一本用完了（如「今日 v4-pro 额度已用完」），并附当前三本账状态。请求中途失败（模型报错）不回滚计数（简单、可解释；代价是极少数失败会占用一次额度）。

`GET /api/quota` 返回：
```json
{
  "flash":  {"limit": 80, "used": 12, "remaining": 68},
  "pro":    {"limit": 50, "used": 3,  "remaining": 47},
  "search": {"limit": 30, "used": 0,  "remaining": 30}
}
```
前端每次进入聊天页、发消息后、以及收到 SSE `done` 时刷新显示（侧边栏一个小组件，三行：Flash / V4-Pro / 联网）。

与真实成本的关系：额度按「请求次数」计，便于用户理解；真实 token 用量与搜索次数写入 `usage_events`，运营者用 CLI 汇总查看。

## 九、对话与流式返回

- 前端发消息 `POST /api/conversations/{id}/messages`，body `{content, model, web_search}`，响应 `text/event-stream`；前端用 `fetch + ReadableStream` 解析（EventSource 不支持 POST）。
- 参数校验：`model ∈ {"deepseek-flash", "deepseek-v4-pro"}`；`web_search` 为布尔。
- 后端流程：
  1. 校验会话归属（`conversations.user_id == current_user.id`，否则 404）。
  2. 扣额度（见上）；超限直接 429。
  3. 先插入 user 消息（记录 `web_search`），更新 `conversations.updated_at`（若是首条消息则设置 title）。
  4. 取该会话最近 20 条消息作为上下文（含本条），调用 DeepSeek：
     - `model` 取用户选择；`thinking={"type":"disabled"}`；`stream=True`；`stream_options={"include_usage": true}`；
     - `web_search` 开启时附带 `tools: [{"type":"deepseek_web_search"}, {"type":"deepseek_read_url"}]`（客户端无需执行工具，模型自动调用）；未开启则不传 `tools`；
     - 逐块向前端转发 SSE：`event: delta` + `{"text": "..."}`；
     - 收到最后的 usage 块（DeepSeek 保证 `data: [DONE]` 前的最后一块带 `usage`；开启 `include_usage` 后其余块 `usage` 为 null）后发 `event: done` + `{"usage": {...}, "quota": {三本账}}`，插入 assistant 消息（含 `model`、`token_count`、`is_complete=1`），写一条 `usage_events`（含 `search_count = usage.server_tool_use.tool_search ?? 0`）；
     - 若整个流都没拿到 usage（异常路径）：`token_count` 存 NULL，`usage_events` 的 token 字段存 NULL，不估算；`usage-report` CLI 按「无数据」单独统计行数。
     - 流中途异常（连接断开/上游报错）：若已收到部分内容，按已收到内容入库，assistant 消息 `is_complete=0`；若一个字都没收到，不插入 assistant 消息。两种情况都发 `event: error` + 中文可读文案，保留已插入的用户消息（用户可继续发新消息）。
- SSE 在 FastAPI 中用 `StreamingResponse`，头 `Cache-Control: no-cache`、`X-Accel-Buffering: no`。
- 「重新发送/重试」不单独做接口，但前端在 `is_complete=0` 的消息下方显示「继续生成」按钮，本质是再发一条新的用户消息（V1 可简化为仅提示失败）。
- 上下文截断：V1 直接取最近 20 条（不按 token 预算截断）。`deepseek-v4-pro` 上下文足够大，20 条短对话不会溢出。

## 十、API 一览

```
POST   /api/auth/register        {email, password, display_name, invite_code}
POST   /api/auth/login           {email, password}         → Set-Cookie(access_token)
POST   /api/auth/logout
GET    /api/auth/me              → {id, email, display_name}

GET    /api/conversations                 → [{id, title, updated_at}]
POST   /api/conversations                 → {id, title: "新对话"}
GET    /api/conversations/{id}            → {id, title, messages:[{id, role, content, model, web_search, is_complete, created_at}]}
DELETE /api/conversations/{id}
POST   /api/conversations/{id}/messages   {content, model, web_search} → SSE

GET    /api/quota                → {limit, used, remaining}
```

分页：V1 不实现分页。对话列表与消息列表均为扁平数组（个人使用的数据量在 V1 内可接受）；后续若需要，再加 `?cursor=` 参数，属于增量改动，不破坏现有接口。

统一错误格式 `{"detail": "中文可读消息"}`；401 时前端跳登录页。

## 十一、前端

页面/路由：
- `/login`、`/register`（邀请码输入框在注册页）。
- `/` 聊天页（未登录跳 `/login`）。

聊天页布局：
- 左侧：对话列表（新建按钮、每项标题，悬停显示删除），顶部一个额度小组件，三行分别显示 Flash / V4-Pro / 联网 的今日剩余。
- 右侧：消息区（用户右侧气泡、助手左侧气泡，Markdown 渲染，流式时显示光标/加载态），底部输入框（Enter 发送，Shift+Enter 换行，发送中禁用）。
- 输入框上方工具栏：模型切换（`deepseek-flash` / `deepseek-v4-pro`，默认 `deepseek-flash`，选择记在 localStorage）＋「联网搜索」开关（默认关）；助手消息气泡上标注本条用的模型与是否联网。
- 断线/错误：消息区顶部一条可关闭的错误条。

状态：用 React context 保存当前用户与额度；对话数据用简单 fetch 封装，不引入状态库。

## 十二、目录结构（后端）

```
backend/
  app/
    main.py            # FastAPI 实例、Origin 校验、路由注册
    config.py          # Settings
    db.py              # engine/session
    models.py          # SQLAlchemy 模型
    schemas.py         # Pydantic
    deps.py            # 当前用户（JWT）、Redis 依赖
    routers/
      auth.py
      conversations.py
      chat.py          # SSE
      quota.py
    services/
      llm.py           # DeepSeek 流式封装（模型、联网工具）
      quota.py         # Redis 额度
      invites.py
      auth.py          # JWT 签发/校验、argon2
    cli.py             # create-invite / usage-report
  alembic/
  tests/
  pyproject.toml
```

## 十三、配置项（`.env`）

```
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-flash          # 前端可选 deepseek-v4-pro
DATABASE_URL=mysql+asyncmy://app:app@localhost:3306/chat
REDIS_URL=redis://localhost:6379/0
APP_ORIGIN=http://localhost:5173
DAILY_LIMIT_FLASH=80
DAILY_LIMIT_PRO=50
DAILY_LIMIT_SEARCH=30
JWT_SECRET=                            # 生产必须换成随机 32+ 字节
JWT_TTL_SECONDS=604800
```

## 十四、开发与部署

- 开发：`docker compose up -d`（mysql+redis）→ `alembic upgrade head` → `uvicorn app.main:app --reload`（8000）→ `npm run dev`（5173，Vite proxy `/api` → 8000）。
- 生产：`docker compose` 增加 backend、frontend（Nginx 托管静态文件并反代 `/api`），同域部署，`APP_ORIGIN` 设为真实域名，cookie 加 `Secure`。Dockerfile 各一份。
- `README.md`：一页跑起来步骤 + 邀请码生成命令 + 常见问题。

## 十五、测试

- 后端（pytest，SQLite 不引入 —— 直接用真实 MySQL 的 test 库或 docker 临时库；Redis 用独立 db 号）：
  - 注册：邀请码无效 / 已使用 / 重复邮箱 / 正常注册。
  - 登录：正确 / 错误密码 / 未登录访问受保护接口 401 / 过期与篡改 JWT 401。
  - 越权：A 用户读取 B 的会话 → 404；A 删除 B 的会话 → 404。
  - 额度：flash 超 80 → 429；pro 超 50 → 429；search 开联网超 30 → 429；pro+联网同时扣两本；任一超限时另一本已扣的部分被回滚（原子性）；跨日重置（mock 日期）。
  - SSE：mock LLM 流，断言事件序列 delta → done、`web_search` 开启时 `tools` 参数被传入、`model` 透传；
  - 流中断：部分内容入库且 `is_complete=0`；无 usage 时 `token_count` 为 NULL。
  - `usage_events` 落库：含 model 与 search_count。
  - CLI：邀请码生成/查询，usage-report 汇总（含「无数据」计数）。
- 前端：至少 vitest 覆盖对话列表渲染与 SSE 解析工具函数。
- 手动验收清单写进 README。

## 十六、交给构建者的自由（我的决定，可复核）

- 具体 Redis key 命名、SSE 事件名、前端组件拆分粒度。
- 密码最小长度、邀请码格式与生成算法。
- 上下文条数（20 条），以及 V1 不做 token 预算截断（短对话场景够用）。
- 认证 cookie 名称、TTL 具体值、`usage_events` 具体索引。
- 依赖的具体版本。
- 是否加简单的速率限制（同一用户 1 秒内多次发送的防抖），由构建者按实现方便决定。
- CLI 不做额外身份校验：只有能登录服务器、能执行命令的人才用得了（单人自托管场景接受）。若将来多管理员，再加 `ADMIN_SECRET`。
