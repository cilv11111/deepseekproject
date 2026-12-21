# Task 06：LLM 服务与 SSE 消息流

**Files:**
- Create: `backend/app/services/llm.py`, `backend/app/routers/chat.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_chat_sse.py`

**Interfaces:**
- Consumes: `get_owned_conversation`（Task 05）、`quota.consume` / `quota.snapshot`（Task 04）、`get_current_user`（Task 03）
- Produces:
  - `services/llm.py`：`async def stream_completion(*, model: str, messages: list[dict], web_search: bool) -> AsyncIterator[dict]`
    产出事件形状：`{"type": "delta", "text": str}` / `{"type": "usage", "usage": {"prompt_tokens": int|None, "completion_tokens": int|None, "total_tokens": int|None, "search_count": int}}` / `{"type": "error", "message": "生成中断，请重新发送"}`
  - `routers/chat.py`：`POST /api/conversations/{id}/messages`，body `{content, model, web_search}` → `text/event-stream`

## 全局约束

- 请求参数：`model ∈ settings.allowed_models_list`（否则 422）；`web_search: bool`；`content.strip()` 非空且 `len(content) <= 8000`（否则 422）。
- 校验顺序（**必须严格**）：会话归属 404 → 参数校验 422 → 防抖 429(`debounce`) → 额度 429(`quota`) → 落库 → 构造上下文 → 开流。
- 落库：user 消息存**原文**（只用于判空的 `strip()` 不改变存储值）；首条消息时 `title = content[:30]`；更新 `conversations.updated_at`。
- 上下文：最近 **20** 条（含本条），按 `id` 升序，映射成 `[{"role": ..., "content": ...}]`。
- SSE 行格式：`event: <name>\ndata: <json>\n\n`，事件名仅 `delta` / `done` / `error`。
- `done` 载荷：`{"usage": {...}, "quota": {三本账}}`。
- 失败处理：有内容 → 入库 `is_complete=False`；无内容 → 不入库 assistant 消息；均发 `error`。成功 → `is_complete=True`、`token_count=completion_tokens`。
- `usage_events`：每次请求必写一行（成功、上游报错、客户端中断均写；token 为 None 时如实记 None，`search_count` 记已拿到的值或 0）。
- `asyncio.CancelledError` 必须显式 `raise`，不得被 `except Exception` 吞掉。
- 响应头：`Cache-Control: no-cache`、`X-Accel-Buffering: no`。
- **429 不能靠 `HTTPException`**：其 `detail` 只能是字符串，放不下 `reason`。用 `JSONResponse(status_code=429, content={"detail": ..., "reason": ...})`。
- **monkeypatch 必须打到模块对象上**：`chat.py` 里写 `from app.services import llm as llm_service` 并调用 `llm_service.stream_completion(...)`；若写成 `from app.services.llm import stream_completion`，测试 `setattr(llm_module, ...)` 改不到已绑定的名字。
- **流式落库走可注入的 session factory**：`db.py` 提供 `get_session_factory()`，`chat.py` 以依赖注入接收；测试用 `app.dependency_overrides` 指向测试库 factory。否则流式写入会落到真实 `chat` 库。
- **`_reply_stream` 的 try 必须同时捕获 `CancelledError`（重抛）与普通 `Exception`（转 error 事件）**：上游异常可能直接冒出生成器函数，而不在 `stream_completion` 内部被捕获。
- **测试读落库结果前必须 `await session.rollback()`**：流式落库用独立 session，而测试 session 处于 MySQL REPEATABLE READ 旧快照，不退出事务看不到新行；rollback 会让 ORM 对象过期，需先存下 `user_id` 等值。
- **`search_count` 必须从 `usage.model_extra` 读**（真实调用踩到的坑）：DeepSeek 的 `server_tool_use` 是 OpenAI 规范之外的扩展字段，`openai` SDK 的 `CompletionUsage` 模型字段里没有它，Pydantic 会把它塞进 `model_extra`。写 `getattr(usage, "server_tool_use", None)` 会**永远返回 0**，联网搜索次数就全部丢失。必须先读 `model_extra["server_tool_use"]["tool_search"]`，再回退到属性访问以兼容未来 SDK。已加 `tests/test_llm_unit.py` 守住。
- **mock 测试无法发现上游字段缺失**：`test_chat_sse.py` 整条链路都 mock 掉 `stream_completion`，所以 usage 字段形状的问题一个都测不出来。凡涉及第三方返回结构，必须至少真实调用一次（Task 14 联调正式覆盖）。

## Review Focus 对应测试（本任务承担其中 4 项）

1. 连发 → 防抖 429，第二次不落库、不扣额度
2. 停止生成 → 部分入库 `is_complete=False` + `usage_events` 有行
3. 额度耗尽 → 429 `reason="quota"` + 不落库
4. 空/超长/空白 → 422 + 不落库 + 不扣额度
5. 上游异常文案不得含密钥

## Review Focus 对应测试（本任务承担其中 4 项）

1. 连发 → 防抖 429，第二次不落库、不扣额度
2. 停止生成 → 部分入库 `is_complete=False` + `usage_events` 有行
3. 额度耗尽 → 429 `reason="quota"` + 不落库
4. 空/超长/空白 → 422 + 不落库 + 不扣额度
5. 上游异常文案不得含密钥

- [x] **Step 1: 写失败测试 `tests/test_chat_sse.py`**

用 `monkeypatch` 替换 `app.services.llm.stream_completion` 为受控生成器，并记录收到的参数：

```python
captured = {}

async def fake_stream(*, model, messages, web_search):
    captured.update(model=model, messages=messages, web_search=web_search)
    yield {"type": "delta", "text": "你好"}
    yield {"type": "delta", "text": "！"}
    yield {"type": "usage", "usage": {"prompt_tokens": 10, "completion_tokens": 2,
                                       "total_tokens": 12, "search_count": 0}}
```

必须覆盖的断言（按名称建测试函数）：

| 测试 | 断言 |
|---|---|
| `test_success_flow` | 响应体含 `event: delta` 两条与 `event: done`；assistant 消息 `is_complete=True`、`token_count=2`；`usage_events` 一行且 `model` == 请求值、`search_count=0` |
| `test_model_passed_through` | `captured["model"]` == 请求体的 model |
| `test_invalid_model_422` | `model="gpt-4"` → 422 |
| `test_web_search_tools_passed` | 请求 `web_search=true` → `captured["web_search"] is True`；`false` 时为 `False` |
| `test_blank_content_422` | `"   "` → 422，且 `Message` 表为空 |
| `test_long_content_422` | 8001 字符 → 422 |
| `test_content_stored_verbatim` | 发送 `"  你好  "` → 落库 content 原文含前后空格 |
| `test_quota_exhausted_429` | 先把 flash 计满 → 429 且 body `reason=="quota"`，`Message` 表为空 |
| `test_debounce_429` | 同用户连续两次（间隔 <1s）→ 第二次 429 `reason=="debounce"`，且第二次未落库、未扣额度 |
| `test_other_users_conversation_404` | 用 A 的 cookie 向 B 的会话发消息 → 404 |
| `test_first_message_sets_title` | 首条 content 长 40 字 → `title == content[:30]`，`updated_at` 被更新 |
| `test_context_limited_to_20` | 预置 30 条历史 + 本条 = 31 条 → `captured["messages"]` 长度为 **20**（上限取最近 20 条，原计划误写 21） |
| `test_stream_error_partial_persisted` | 生成器 yield 2 个 delta 后抛异常 → 响应含 `event: error`；assistant 消息 `is_complete=False`；内容为已收部分 |
| `test_stream_error_no_content_not_persisted` | 生成器立即抛异常 → 无 assistant 消息 |
| `test_no_usage_still_done` | 只 yield delta 无 usage → 收到 `done`，`token_count is None` |
| `test_error_message_has_no_secret` | 错误事件文案 == "生成中断，请重新发送"，且全文不含 `sk-` / `api_key` |
| `test_cancel_persists_partial` | 模拟 `CancelledError`（生成器内 `raise asyncio.CancelledError`）→ assistant 消息 `is_complete=False` 且 `usage_events` 有一行 |

- [x] **Step 2: 运行，确认失败**

Run: `pytest tests/test_chat_sse.py -v`
Expected: FAIL（导入或 404）—— 实测 `ImportError: cannot import name 'llm' from 'app.services'`。

- [x] **Step 3: 实现 `services/llm.py`**

```python
client = AsyncOpenAI(api_key=settings.deepseek_api_key, base_url=settings.deepseek_base_url)
kwargs = dict(model=model, messages=messages, stream=True,
              stream_options={"include_usage": True},
              extra_body={"thinking": {"type": "disabled"}})
if web_search:
    kwargs["tools"] = [{"type": "deepseek_web_search"}, {"type": "deepseek_read_url"}]
```

遍历 chunk：`choices[0].delta.content` 非空 yield delta；`chunk.usage` 非空 yield usage（`prompt_tokens`、`completion_tokens`、`total_tokens`、`search_count = usage.server_tool_use.tool_search or 0`）。`except Exception` → yield error 固定文案（不打印原始异常到响应）。

- [x] **Step 4: 实现 `routers/chat.py`**

- 防抖键 `debounce:{user_id}`，`await redis.set(key, "1", nx=True, px=1000)` 返回 None → 429 `{"detail":"操作太快，请稍后再试","reason":"debounce"}`。
- 额度失败 → 429 `{"detail": f"今日 {exhausted} 额度已用完，明天 0 点重置", "reason": "quota"}`。注意 `exhausted` 展示名映射：`flash→Flash`、`pro→V4-Pro`、`search→联网`。
- 生成器：

```python
async def event_stream():
    parts: list[str] = []
    usage = None
    try:
        async for ev in stream_completion(model=..., messages=..., web_search=...):
            if ev["type"] == "delta":
                parts.append(ev["text"])
                yield sse("delta", {"text": ev["text"]})
            elif ev["type"] == "usage":
                usage = ev["usage"]
            elif ev["type"] == "error":
                yield sse("error", {"message": ev["message"]})
                return
        # 成功：落库 assistant + usage_events，再发 done
        yield sse("done", {"usage": usage, "quota": await quota.snapshot(...)})
    except asyncio.CancelledError:
        raise
    finally:
        # 落库（用独立 session，不能复用请求 session 已关闭生命周期）
        ...
```

- **关键**：`StreamingResponse` 的生成器生命周期可能长于依赖注入的 session —— 用 `SessionLocal()` 在 `finally` 里开独立会话落库，避免 `Session is closed`。这一点必须写进实现，测试里要覆盖（`test_cancel_persists_partial` 会暴露）。
- `done` 必须在落库之后或之前均可，但额度快照应在最终。

- [x] **Step 5: 运行通过**

Run: `pytest tests/test_chat_sse.py -v`
Expected: PASS —— 实测 `23 passed in 3.31s`；全量 `91 passed in 7.55s`；真实 `chat` 库未被污染（messages/usage_events 均为 0）。

- [x] **Step 6: 提交**

```bash
git add backend/app backend/tests
git commit -m "feat(流式聊天接口):step 4 - 实现 SSE 流式回复、防抖、额度校验与中断落库"
```
