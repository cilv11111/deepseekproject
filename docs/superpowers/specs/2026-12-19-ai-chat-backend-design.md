# 多用户 AI 对话应用 · 后端设计

日期：2026-12-19
状态：已批准（2026-12-19）
总览：`2026-12-19-ai-chat-app-design.md`

## 一、职责边界

后端负责：账号与邀请码、JWT 鉴权、对话与消息持久化、每日额度扣减、调用 DeepSeek 并流式转发、记录成本数据、管理 CLI。

后端**不负责**：页面渲染、Markdown 展示、模型选择 UI（前端只把选择作为参数传来）。

安全底线：DeepSeek API Key 只存在于后端环境变量；任何响应体、日志都不出现它。

## 二、技术选型

- FastAPI（async 路由）
- SQLAlchemy 2.0 async + `asyncmy` 驱动，MySQL 8
- Alembic 迁移
- Pydantic v2 + `pydantic-settings`
- Redis（`redis.asyncio`），只用于每日额度计数
- `argon2-cffi` 密码哈希
- `PyJWT` 签发/校验 JWT
- `openai` Python SDK 指向 `https://api.deepseek.com`（流式对话）
- `pytest` + `pytest-asyncio` + `httpx`（测试）

## 三、目录结构

```
backend/
  app/
    main.py            # FastAPI 实例、Origin 校验中间件、路由注册
    config.py          # Settings（.env）
    db.py              # engine / async session
    models.py          # SQLAlchemy 模型
    schemas.py         # Pydantic 请求/响应体
    deps.py            # get_current_user（JWT）、get_redis
    routers/
      auth.py          # register / login / logout / me
      conversations.py # 列表 / 新建 / 详情 / 删除
      chat.py          # SSE 消息流
      quota.py         # 今日额度查询
    services/
      auth.py          # JWT 签发校验、argon2
      invites.py       # 邀请码生成与原子消耗
      quota.py         # Redis Lua 额度扣减
      llm.py           # DeepSeek 流式封装
    cli.py             # create-invite / usage-report
  alembic/
  tests/
  pyproject.toml
```

## 四、配置项（`.env`）

```
DEEPSEEK_API_KEY=
DEEPSEEK_BASE_URL=https://api.deepseek.com
DATABASE_URL=mysql+asyncmy://app:app@localhost:3306/chat
REDIS_URL=redis://localhost:6379/0
APP_ORIGIN=http://localhost:5173
DAILY_LIMIT_FLASH=80
DAILY_LIMIT_PRO=50
DAILY_LIMIT_SEARCH=30
DAILY_INVITE_LIMIT=3
MESSAGE_MIN_INTERVAL_MS=1000      # 同一用户发消息的最小间隔
JWT_SECRET=              # 生产必须换成随机 32+ 字节
JWT_TTL_SECONDS=604800
ALLOWED_MODELS=deepseek-flash,deepseek-v4-pro
```

启动时校验：`JWT_SECRET` 为空或过短则直接拒绝启动（避免默认弱密钥上线）。

## 五、数据模型（MySQL 8，utf8mb4）

```
users
  id            BIGINT PK AUTO_INCREMENT
  email         VARCHAR(255) UNIQUE NOT NULL        -- 存小写
  password_hash VARCHAR(255) NOT NULL               -- argon2id
  display_name  VARCHAR(60) NOT NULL
  created_at    DATETIME NOT NULL

invite_codes
  code          VARCHAR(32) PK                      -- 如 "FD-8K2M-QX7A"
  note          VARCHAR(100) NULL
  created_by    BIGINT NULL FK users.id             -- NULL = 管理员通过 CLI 生成
  used_by       BIGINT NULL FK users.id
  used_at       DATETIME NULL
  created_at    DATETIME NOT NULL
  INDEX (created_by, created_at)

conversations
  id            BIGINT PK AUTO_INCREMENT
  user_id       BIGINT FK users.id NOT NULL
  title         VARCHAR(100) NOT NULL               -- 首条用户消息前 30 字
  created_at    DATETIME NOT NULL
  updated_at    DATETIME NOT NULL                   -- 列表按此倒序
  INDEX (user_id, updated_at)

messages
  id              BIGINT PK AUTO_INCREMENT
  conversation_id BIGINT FK conversations.id NOT NULL
  role            ENUM('user','assistant') NOT NULL
  content         MEDIUMTEXT NOT NULL
  model           VARCHAR(40) NULL                  -- 仅 assistant
  web_search      TINYINT(1) NOT NULL DEFAULT 0     -- 仅 user
  token_count     INT NULL                          -- 仅 assistant，输出 token
  is_complete     TINYINT(1) NOT NULL DEFAULT 1     -- assistant 流中断置 0
  created_at      DATETIME NOT NULL
  INDEX (conversation_id, id)

usage_events                     -- 每次模型请求一行，仅运营者可见
  id                BIGINT PK AUTO_INCREMENT
  user_id           BIGINT FK users.id
  day               DATE                          -- Asia/Shanghai
  model             VARCHAR(40) NOT NULL
  prompt_tokens     INT NULL
  completion_tokens INT NULL
  search_count      INT NOT NULL DEFAULT 0        -- tool_search 计费次数
  created_at        DATETIME NOT NULL
  INDEX (user_id, day)
```

- 迁移全部走 Alembic，禁止 `create_all` 上线。
- 删除对话为硬删除，`ON DELETE CASCADE` 删 messages。
- 时间统一存 UTC，`day` 字段与额度按 `Asia/Shanghai` 折算。

## 六、认证

### 注册 `POST /api/auth/register`
Body：`{email, password, display_name, invite_code}`

- 邮箱 `strip().lower()`，校验格式与唯一（唯一冲突也返回通用文案，不做账号枚举）。
- 密码最少 8 位。
- 邀请码原子消耗：同一事务内 `SELECT ... FOR UPDATE` 该行，`used_by IS NULL` 才继续；写 `used_by/used_at`，创建用户，提交。失败 → 400「邀请码无效或已被使用」。
- 成功后直接签发 JWT 并 `Set-Cookie`（注册即登录），响应 `{id, email, display_name, expires_at}`。

### 登录 `POST /api/auth/login`
Body：`{email, password}`

- 邮箱不存在与密码错误返回同一句「邮箱或密码不正确」（401）。
- 成功：签发 JWT（HS256，`sub=str(user.id)`，`iat`，`exp=now+JWT_TTL_SECONDS`，`jti` 随机），
  `Set-Cookie: access_token=<jwt>; HttpOnly; SameSite=Lax; Path=/; Max-Age=604800`，生产环境加 `Secure`。
- 响应 `{id, email, display_name, expires_at}`，**不含 token**。

### 鉴权
`get_current_user` 依赖：从 cookie 读 `access_token` → `PyJWT.decode`（校验签名、`exp`，算法白名单 `["HS256"]`）→ 取 `sub` 查库 → 返回 user。任何失败 401，`detail="请先登录"`。

JWT 无状态，Redis 不存会话。登出 `POST /api/auth/logout` 只 `delete_cookie`。

### 防 CSRF / 跨域
- 所有非 GET 请求（POST/PUT/PATCH/DELETE，含 SSE 的 POST）校验 `Origin` 头：必须等于 `APP_ORIGIN`；缺失或不匹配 → 403。在中间件里统一做，路由不各自重复。
- 不启用 CORS 中间件（开发走 Vite proxy，生产走 Nginx 同域反代 `/api`）。

### 邀请码：管理员 CLI 生成 + 用户自助生成

两种来源写进同一张表，用 `created_by` 区分：

- 管理员（CLI）：`created_by = NULL`，不限数量，可带备注 —— 用于冷启动。
- 用户（网页）：`created_by = 当前用户 id`，**每人每天最多 3 个**（`DAILY_INVITE_LIMIT`，可配）。

```
GET  /api/invites      → [{code, used_by_display_name | null, used_at, created_at}]  -- 仅自己生成的
POST /api/invites      → {code}                                                       -- 生成 1 个
```

自助生成规则：

- 必须已登录。
- 每日上限用 **SQL 计数**（`created_by = me AND created_at >= 今日 00:00 北京时间`）判断，不用 Redis —— 生成频次低，SQL `COUNT` 足够且天然一致。超限 → 429「今日邀请码生成次数已用完」。
- 生成后立即返回码，单次使用（沿用现有消耗逻辑）。
- 已被使用的邀请码在列表中显示使用者的 `display_name`（只显示昵称，不显示邮箱）。
- 用户**不能**查看或作废别人生成的邀请码；`GET` 只返回 `created_by = me` 的行。

为什么要限：每个被邀请者都会消耗 API 额度，邀请链如果不封顶，失控的就是账单和滥用面。3 个/天足够把朋友拉进来。

## 七、每日额度（Redis）

三本独立账，按用途计：

| 账本 | 触发 | 上限 |
|------|------|------|
| `flash` | 用 `deepseek-flash` 发一条消息 | 80/天 |
| `pro` | 用 `deepseek-v4-pro` 发一条消息 | 50/天 |
| `search` | 本条消息开启联网 | 30/天 |

一条开了联网的 pro 消息同时扣 `pro` 与 `search` 各 1 次。

键：
```
quota:{user_id}:{YYYY-MM-DD}:flash
quota:{user_id}:{YYYY-MM-DD}:pro
quota:{user_id}:{YYYY-MM-DD}:search
```
日期按 `Asia/Shanghai` 取，TTL 设为到次日 00:00（北京时间）的剩余秒数 + 60 秒余量。

### 扣减（Lua 原子脚本）

参数：`keys = [本次要扣的键...]`，`limits = [对应上限...]`

```
local n = #KEYS
-- 先全部 INCR，记录哪些是新键（用于设 TTL）
for i = 1, n do
  local v = redis.call('INCR', KEYS[i])
  if v == 1 then redis.call('EXPIRE', KEYS[i], ARGV[3]) end
  if v > tonumber(ARGV[2 + i]) then
    -- 回滚本次已 INCR 的全部
    for j = 1, n do redis.call('DECR', KEYS[j]) end
    return {-i}   -- 负数表示第 i 本超限
  end
end
-- 返回三本账现值（按固定顺序读取）
return {used_flash, used_pro, used_search}
```

实际实现按上面语义写，具体返回值编码由构建者定（建议：返回 `{ok, 超限的账本名, 三本已用数}`）。

- 超限：后端返回 **429**（在开始 SSE 之前，普通 JSON 响应），响应体 `{"detail": "今日 v4-pro 额度已用完，明天 0 点重置", "reason": "quota"}`。
- 请求中途失败（模型报错）**不回滚**额度。
- 查询 `GET /api/quota` 只读不写，返回：
```json
{
  "flash":  {"limit": 80, "used": 12, "remaining": 68},
  "pro":    {"limit": 50, "used": 3,  "remaining": 47},
  "search": {"limit": 30, "used": 0,  "remaining": 30}
}
```
键不存在时 `used=0`。

## 八、对话接口

```
GET    /api/conversations                 → [{id, title, updated_at}]  （按 updated_at 倒序）
POST   /api/conversations                 → {id, title: "新对话"}
GET    /api/conversations/{id}            → {id, title, messages:[{id, role, content, model, web_search, is_complete, created_at}]}
DELETE /api/conversations/{id}            → 204
POST   /api/conversations/{id}/messages   {content, model, web_search} → text/event-stream
```

- 所有会话接口先校验归属：`conversations.user_id == current_user.id`，否则 **404**（不用 403，避免泄露 id 是否存在）。
- 不实现分页（V1 扁平数组）。
- 统一错误格式 `{"detail": "中文可读消息"}`。

## 九、SSE 消息流

### 请求校验（在返回流之前完成）
1. 会话归属 → 404。
2. `model ∈ ALLOWED_MODELS`，否则 422；`web_search` 布尔；`content` 去空格后不能为空、长度上限 8000 字符。
3. **同用户防抖**：Redis `SET debounce:{user_id} 1 NX PX 1000`；
   - 成功拿到锁 → 继续；
   - 拿不到（1 秒内已发过一次）→ **429**，`detail="操作太快，请稍后再试"`。该请求不扣额度、不落库。
   - 前端在 429 时不要把它当成额度耗尽，按 `code` 区分（额度 429 与防抖 429 的 `detail` 文案不同，前端只看文案或后端在响应体加 `reason: "debounce" | "quota"` —— **建议加 `reason` 字段**，更可靠）。
4. 扣额度 → 超限 429（JSON，`reason="quota"`）。
5. 落库 user 消息；若是首条消息，用 content 前 30 字设 title；更新 `conversations.updated_at`。
6. 构造上下文：该会话最近 20 条消息（含本条），`role/content` 映射成 DeepSeek messages。

以上任何一步失败都在 SSE 开始前返回普通 JSON，前端不会收到半截流。

防抖说明：1 秒间隔对真人无感（正常打字回复远超 1 秒），但能挡住双击、脚本重放、前端 bug 导致的重复提交。锁不释放（靠 PX 过期），无需显式删除。

### 流式响应
`StreamingResponse(media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`

事件格式（`event:` 行 + `data:` JSON 行 + 空行）：

```
event: delta
data: {"text": "你好"}

event: delta
data: {"text": "！"}

event: done
data: {"usage": {"prompt_tokens": 123, "completion_tokens": 45, "total_tokens": 168}, "quota": {"flash": {...}, "pro": {...}, "search": {...}}}

event: error
data: {"message": "生成中断，请重新发送"}
```

### 调用 DeepSeek
- `model` = 请求的模型
- `thinking={"type":"disabled"}`
- `stream=True`
- `stream_options={"include_usage": True}`
- `web_search=True` 时附 `tools=[{"type":"deepseek_web_search"},{"type":"deepseek_read_url"}]`，否则不传该字段
- 不设 `max_tokens`（用服务端默认）

### 结束与异常
- 正常：DeepSeek 保证 `data: [DONE]` 前最后一块带 `usage`（开启 `include_usage` 后其余块 `usage` 为 null）。拿到后：
  - 插入 assistant 消息（`model`、`token_count=completion_tokens`、`is_complete=1`）
  - 写 `usage_events`（`model`、`prompt_tokens`、`completion_tokens`、`search_count=usage.server_tool_use.tool_search ?? 0`）
  - 发 `event: done`，附 usage 与最新三本额度。
- 流正常结束但**始终没拿到 usage**：不估算 token，`token_count` 存 NULL，`usage_events` 的 token 字段存 NULL，仍发 `done`。
- 流中途异常（上游报错、连接断）：
  - 已收到部分内容 → 按已收到内容入库，`is_complete=0`
  - 一个字都没收到 → 不插入 assistant 消息
  - 发 `event: error` + 中文文案；已插入的 user 消息保留。
- 客户端断开（用户点了「停止生成」，`asyncio.CancelledError`）：
  - 立即停止向上游读取，**丢弃上游未消费的流**；
  - 已收到内容按上面规则入库（有内容 → `is_complete=0`；无内容 → 不插入 assistant 消息）；
  - 仍然尽量写一条 `usage_events`：如果上游在断开前已经吐了 usage（通常没有），就记真实值；否则 token 字段存 NULL。**不能因为用户点了停止就少记一次请求**。
  - 在异步生成器里要正确捕获 `CancelledError`，不要吞掉、不要试图再写 SSE 事件（连接已断）。
  - 注意：`CancelledError` 一旦被意义不明地 `except Exception` 吞掉，Starlette 会继续跑完生成器，客户端断开却还在花 API 钱 —— 实现时要用 `except asyncio.CancelledError: raise` 显式重抛，或只在 `finally` 里做落库。
- DeepSeek 返回的错误体（如 400/401）要转成用户可读文案，不能把原始错误或 key 信息透给前端。

## 十、CLI（`python -m app.cli`）

```
create-invite [--note "给小王"] [--count 3]   # 管理员生成（created_by = NULL）
list-invites [--mine]                         # 列出全部邀请码及生成者/使用者
usage-report [--day 2026-12-19 | --from --to] # 按用户汇总：请求数、prompt/completion tokens、搜索次数、按当前价格估算成本
```

网页端的自助生成与 CLI 生成写同一张表，CLI 的 `created_by` 为 NULL。`list-invites` 输出应包含「生成者」（管理员 / 某用户）。

- 不做额外身份校验（能执行命令即可）。
- `usage-report` 按模型分开统计，价格用配置或常量表（flash / v4-pro 各输入、输出、缓存命中价），估算值标注「约」。
- 「无 usage 数据」的请求单独一行计数。

## 十一、测试（pytest，连真实 MySQL test 库 + Redis 独立 db 号）

- 注册：邀请码无效 / 已使用 / 重复邮箱 / 正常注册；并发的同一邀请码只有一人成功。
- 登录：正确 / 错误密码 / 未登录受保护接口 401 / 过期 JWT 401 / 篡改签名 401。
- 越权：A 读 B 的会话 → 404；A 删 B 的会话 → 404；A 给 B 的会话发消息 → 404。
- 额度：
  - flash 第 81 次 → 429；pro 第 51 次 → 429；search 第 31 次 → 429
  - pro + 联网：两本各 +1
  - search 已满但 pro 未满 → 429 且 **pro 的计数不被增加**（回滚正确）
  - mock 日期跨日后归零
- Origin：非 GET 缺 Origin / Origin 不匹配 → 403。
- 防抖：同一用户连续两次发消息，第二次 429 `reason="debounce"`，且不扣额度、不落库；间隔超过 1 秒后正常。
- 邀请码自助生成：每天第 4 个 → 429；只能看到自己生成的；用完的码显示使用者昵称。
- 停止生成：mock LLM 吐 3 块后客户端中断，断言 assistant 消息 `is_complete=0` 且内容等于已收到部分、`usage_events` 有记录（token 为 NULL）。
- SSE（mock LLM）：
  - 事件序列 `delta*` → `done`，assistant 消息落库、`usage_events` 落库
  - `web_search=True` 时传给 SDK 的 `tools` 存在；`False` 时不存在
  - `model` 透传
  - 中途抛异常：部分内容入库且 `is_complete=0`，收到 `error` 事件
  - 无 usage：`token_count` 为 NULL，仍发 `done`
- CLI：邀请码生成与 usage-report 汇总（含无数据计数）。

## 十二、部署

- 开发：`docker compose up -d`（mysql + redis）→ `alembic upgrade head` → `uvicorn app.main:app --reload --port 8000`。
- 生产：Dockerfile（python slim / uv 或 pip 安装依赖，`uvicorn` 单进程 + 可选 gunicorn workers）；docker-compose 增加 mysql、redis、backend。
- 生产必配：`APP_ORIGIN` 为真实域名；`JWT_SECRET` 随机且保密；cookie 加 `Secure`；MySQL 与 Redis 不对外暴露端口。
- SSE 部署注意：Nginx 反代需关闭 buffering（`proxy_buffering off`，或依赖 `X-Accel-Buffering: no`）；streaming 超时设长（如 `proxy_read_timeout 300s`）。

## 十三、交给构建者的自由

- Redis Lua 脚本返回值编码、内部函数拆分。
- 显式 `max_tokens` 是否设置（默认不设）。
- 密码最小长度细节以外的校验规则。
- 邀请码格式与生成算法、`list-invites` 输出样式。
- 价格常量表放在配置还是代码常量。
- 是否加同用户 1 秒防抖。
- 日志格式与是否打印请求耗时。
