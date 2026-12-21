"""llm.py 的纯单元测试：不触碰网络，只验证 usage 解析与事件归一化。"""

import pytest

from app.services.llm import GENERIC_ERROR_MESSAGE, _search_count_from


class FakeUsage:
    """模拟 openai SDK 的 CompletionUsage：扩展字段落在 model_extra。"""

    def __init__(self, extra: dict | None = None):
        self.prompt_tokens = 10
        self.completion_tokens = 2
        self.total_tokens = 12
        self.model_extra = extra or {}


def test_search_count_reads_model_extra():
    """DeepSeek 的 server_tool_use 不在 SDK 属性上，只在 model_extra 里。"""
    usage = FakeUsage({"server_tool_use": {"tool_search": 2, "tool_fetch": 0}})
    assert _search_count_from(usage) == 2


def test_search_count_zero_when_absent():
    assert _search_count_from(FakeUsage({})) == 0


def test_search_count_zero_when_model_extra_is_none():
    usage = FakeUsage()
    usage.model_extra = None
    assert _search_count_from(usage) == 0


def test_search_count_handles_object_style():
    """兼容未来 SDK 把 server_tool_use 提升为正式属性。"""

    class Obj:
        tool_search = 3

    usage = FakeUsage({})
    usage.server_tool_use = Obj()  # 属性形式
    assert _search_count_from(usage) == 3


def test_search_count_ignores_missing_tool_search():
    usage = FakeUsage({"server_tool_use": {"tool_fetch": 5}})
    assert _search_count_from(usage) == 0


def test_generic_error_message_is_chinese_and_safe():
    assert GENERIC_ERROR_MESSAGE == "生成中断，请重新发送"
    assert "sk-" not in GENERIC_ERROR_MESSAGE
    assert "api_key" not in GENERIC_ERROR_MESSAGE.lower()
