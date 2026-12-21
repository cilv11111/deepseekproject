"""DeepSeek 流式调用封装。

产出统一事件：
- {"type": "delta", "text": str}
- {"type": "usage", "usage": {...}}
- {"type": "error", "message": "生成中断，请重新发送"}

异常一律转成固定文案的 error 事件，原始异常与密钥绝不外泄。
"""

from collections.abc import AsyncIterator

from openai import AsyncOpenAI

from app.config import settings

GENERIC_ERROR_MESSAGE = "生成中断，请重新发送"

# DeepSeek 服务端限制：v4-pro 不支持 server_tool_use（联网工具）。
# 触发时上游返回 400，原文含 "server-side tool calls ... unavailable for model deepseek-v4-pro"。
WEB_SEARCH_UNSUPPORTED_MESSAGE = (
    "deepseek-v4-pro 不支持联网搜索，请切换到 deepseek-flash 后重试"
)

WEB_TOOLS = [
    {"type": "deepseek_web_search"},
    {"type": "deepseek_read_url"},
]


def _error_message_for(exc: BaseException) -> str:
    """把上游异常映射成用户可读文案。

    只认已知的服务端限制；其余一律落到笼统文案，绝不透出原始异常
    （原文可能含 key、内部路径等信息）。
    """
    text = str(getattr(exc, "message", "") or exc).lower()
    status = getattr(exc, "status_code", None)

    if status == 400 and "server-side tool calls" in text and "deepseek-v4-pro" in text:
        return WEB_SEARCH_UNSUPPORTED_MESSAGE

    return GENERIC_ERROR_MESSAGE


def build_client() -> AsyncOpenAI:
    return AsyncOpenAI(
        api_key=settings.deepseek_api_key,
        base_url=settings.deepseek_base_url,
    )


def _search_count_from(usage) -> int:  # noqa: ANN001 - SDK 对象
    """取联网搜索的计费次数。

    DeepSeek 在 usage 里返回 server_tool_use（OpenAI 规范之外的扩展字段），
    openai SDK 不把它解析成属性，而是放进 Pydantic 的 model_extra。
    只读属性会永远拿到 0 —— 必须读 model_extra。
    """
    server_tool_use = None

    extra = getattr(usage, "model_extra", None)
    if isinstance(extra, dict):
        server_tool_use = extra.get("server_tool_use")

    if server_tool_use is None:
        # 兼容未来 SDK 若把它提升为正式属性
        server_tool_use = getattr(usage, "server_tool_use", None)

    if server_tool_use is None:
        return 0
    if isinstance(server_tool_use, dict):
        return int(server_tool_use.get("tool_search", 0) or 0)
    return int(getattr(server_tool_use, "tool_search", 0) or 0)


async def stream_completion(
    *,
    model: str,
    messages: list[dict],
    web_search: bool,
) -> AsyncIterator[dict]:
    kwargs: dict = {
        "model": model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "extra_body": {"thinking": {"type": "disabled"}},
    }
    if web_search:
        kwargs["tools"] = WEB_TOOLS

    try:
        client = build_client()
        stream = await client.chat.completions.create(**kwargs)
        async for chunk in stream:
            choices = getattr(chunk, "choices", None) or []
            if choices:
                delta = getattr(choices[0], "delta", None)
                text = getattr(delta, "content", None) if delta is not None else None
                if text:
                    yield {"type": "delta", "text": text}

            usage = getattr(chunk, "usage", None)
            if usage is not None:
                yield {
                    "type": "usage",
                    "usage": {
                        "prompt_tokens": getattr(usage, "prompt_tokens", None),
                        "completion_tokens": getattr(usage, "completion_tokens", None),
                        "total_tokens": getattr(usage, "total_tokens", None),
                        "search_count": _search_count_from(usage),
                    },
                }
    except Exception as exc:  # noqa: BLE001 - 任何上游错误都归一化
        yield {"type": "error", "message": _error_message_for(exc)}
