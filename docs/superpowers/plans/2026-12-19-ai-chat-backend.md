# 多用户 AI 对话应用 · 后端实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking。

**Goal:** 后端交付：JWT 认证、邀请码（CLI + 自助）、对话持久化、Redis 三本额度、DeepSeek 流式转发、防抖与停止生成、成本记录与 CLI。

**Spec:** [`../specs/2026-12-19-ai-chat-backend-design.md`](../specs/2026-12-19-ai-chat-backend-design.md)
**总览与前端:** [`../specs/2026-12-19-ai-chat-app-design.md`](../specs/2026-12-19-ai-chat-app-design.md) / [`2026-12-19-ai-chat-frontend.md`](2026-12-19-ai-chat-frontend.md)

## 任务清单

| # | 任务 | 文件 |
|---|------|------|
| 00 | 初始化仓库与基础文件（前后端共用） | [`tasks/shared/00-repo-init.md`](tasks/shared/00-repo-init.md) |
| 01 | 后端骨架、配置、数据库与迁移 | [`tasks/backend/01-scaffold.md`](tasks/backend/01-scaffold.md) |
| 02 | 邀请码服务 | [`tasks/backend/02-invite-service.md`](tasks/backend/02-invite-service.md) |
| 03 | 认证（JWT + argon2）与 auth 路由 | [`tasks/backend/03-auth.md`](tasks/backend/03-auth.md) |
| 04 | 额度服务（Redis Lua） | [`tasks/backend/04-quota.md`](tasks/backend/04-quota.md) |
| 05 | 对话 CRUD 路由 | [`tasks/backend/05-conversations.md`](tasks/backend/05-conversations.md) |
| 06 | LLM 服务与 SSE 流 | [`tasks/backend/06-chat-sse.md`](tasks/backend/06-chat-sse.md) |
| 07 | 用户自助邀请码路由 | [`tasks/backend/07-invite-routes.md`](tasks/backend/07-invite-routes.md) |
| 08 | 管理 CLI | [`tasks/backend/08-cli.md`](tasks/backend/08-cli.md) |
| 14 | 端到端联调与手动验收（前后端共用） | [`tasks/shared/14-e2e-acceptance.md`](tasks/shared/14-e2e-acceptance.md) |

**执行顺序：00 → 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08。** 06 依赖 04 与 05；07 依赖 02 与 03。其余顺序不可乱。

## Global Constraints（每个任务文件内也各有一份）

- 技术栈固定：FastAPI + MySQL + Redis，Python 3.11+。不得替换。
- 字段名、接口路径、JSON 形状以 `../specs/2026-12-19-ai-chat-backend-design.md` 为准。
- 额度：`flash=80`、`pro=50`、`search=30`（每日，Asia/Shanghai）。
- 自助邀请码：每人每天 3 个。
- 同一用户发消息最小间隔 1000ms（Redis `SET NX PX 1000`）。
- JWT：HS256，`sub=str(user_id)`，7 天；cookie `access_token`，`HttpOnly; SameSite=Lax; Path=/`，生产加 `Secure`。
- 429 响应体固定含 `reason`：`"quota"` 或 `"debounce"`。
- 非本人资源一律 **404**，不返回 403。
- 上下文取最近 **20** 条；单条 `content` 上限 **8000** 字符，空内容 → **422**。
- DeepSeek：`thinking={"type":"disabled"}`、`stream=True`、`stream_options={"include_usage": True}`；模型白名单 `deepseek-flash` / `deepseek-v4-pro`。
- 中文错误文案；统一 `{"detail": "..."}`。
- 密钥不得进入响应或日志。
- Python 环境：`backend/.venv`；Windows 下激活命令 `. .venv/Scripts/activate`。

## Review Focus（后端部分）

1. **连点/回车连发**：必须被 1 秒防抖挡住，不得产生两条并发上游请求或重复扣额度。
2. **停止生成**：必须停止读上游、已收内容入库且 `is_complete=0`，并仍记一条 `usage_events`；`CancelledError` 必须显式重抛。
3. **配额边界与跨日**：第 81/51/31 次必须 429；跨北京时间 00:00 归零；`pro+联网` 超限时另一本不得被扣。
4. **越权与失效凭证**：他人 id → 404；篡改/过期 JWT → 401；不得泄露资源是否存在。
5. **空/超长/全空白内容**：拒绝且不落库、不扣额度。

## 完成标准

- `pytest -v` 全绿（`backend/`）。
- `docs/manual-acceptance.md` 中后端相关项全部通过。
- 无密钥出现在日志、响应或错误文案（有断言覆盖 `sk-` / `api_key` 字样）。
