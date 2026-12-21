"""llm.py 上游错误映射：把已知的 400 转成用户能看懂的文案。"""

import pytest

from app.services import llm as llm_module
from app.services.llm import (
    GENERIC_ERROR_MESSAGE,
    WEB_SEARCH_UNSUPPORTED_MESSAGE,
    _error_message_for,
)


class FakeBadRequest(Exception):
    """模拟 openai.BadRequestError：status_code=400，message 为服务端原文。"""

    def __init__(self, message: str):
        super().__init__(message)
        self.status_code = 400
        self.message = message


def test_v4_pro_web_search_message_is_specific():
    """DeepSeek 明确说 v4-pro 不支持 server_tool_use。"""
    exc = FakeBadRequest(
        "Error code: 400 - The server-side tool calls (deepseek_web_search, "
        "deepseek_read_url) and the title generation feature are unavailable "
        "for model deepseek-v4-pro. Please use deepseek-flash instead."
    )
    msg = _error_message_for(exc)
    assert msg == WEB_SEARCH_UNSUPPORTED_MESSAGE
    assert "v4-pro" in msg
    assert "联网" in msg


def test_unknown_error_falls_back_to_generic():
    exc = RuntimeError("something exploded")
    assert _error_message_for(exc) == GENERIC_ERROR_MESSAGE


def test_unknown_400_uses_generic():
    exc = FakeBadRequest("Error code: 400 - invalid request body")
    assert _error_message_for(exc) == GENERIC_ERROR_MESSAGE


def test_error_message_for_never_leaks_key():
    exc = FakeBadRequest("Error code: 401 - api key sk-abc123 is invalid")
    msg = _error_message_for(exc)
    assert "sk-abc123" not in msg
    assert "api_key" not in msg.lower()


@pytest.mark.asyncio
async def test_stream_completion_yields_specific_message_on_tool_400(monkeypatch):
    """端到端：上游抛 v4-pro 工具错误时，产出明确文案而非笼统文案。"""

    async def boom(**kwargs):
        raise FakeBadRequest(
            "Error code: 400 - The server-side tool calls are unavailable "
            "for model deepseek-v4-pro"
        )

    class FakeStream:
        pass

    class FakeClient:
        class chat:
            class completions:
                @staticmethod
                async def create(**kwargs):
                    return await boom(**kwargs)

    monkeypatch.setattr(llm_module, "build_client", lambda: FakeClient())

    events = []
    async for ev in llm_module.stream_completion(
        model="deepseek-v4-pro", messages=[{"role": "user", "content": "hi"}], web_search=True
    ):
        events.append(ev)

    assert len(events) == 1
    assert events[0]["type"] == "error"
    assert events[0]["message"] == WEB_SEARCH_UNSUPPORTED_MESSAGE
