"""系统提示：把当前日期与联网指令注入请求。"""

from datetime import datetime, timezone

from app.services.llm import build_messages, build_system_prompt


def test_system_prompt_contains_today_beijing():
    now = datetime(2026, 12, 21, 4, 0, tzinfo=timezone.utc)  # 北京 12:00
    prompt = build_system_prompt(now)

    assert "2026年12月21日" in prompt
    assert "北京时间" in prompt


def test_system_prompt_uses_beijing_date_not_utc():
    """UTC 12-20 16:00 已是北京 12-21。"""
    now = datetime(2026, 12, 20, 16, 30, tzinfo=timezone.utc)
    prompt = build_system_prompt(now)

    assert "2026年12月21日" in prompt
    assert "2026年12月20日" not in prompt


def test_system_prompt_always_mentions_web_search():
    prompt = build_system_prompt()
    assert "联网搜索" in prompt


def test_build_messages_prepends_system():
    history = [
        {"role": "user", "content": "你好"},
        {"role": "assistant", "content": "你好！"},
        {"role": "user", "content": "今天几号？"},
    ]
    messages = build_messages(history)

    assert messages[0]["role"] == "system"
    assert "2026" in messages[0]["content"] or "联网搜索" in messages[0]["content"]
    assert messages[1:] == history


def test_build_messages_does_not_duplicate_existing_system():
    history = [
        {"role": "system", "content": "自定义提示"},
        {"role": "user", "content": "你好"},
    ]
    messages = build_messages(history)

    assert messages[0] == {"role": "system", "content": "自定义提示"}
    assert len(messages) == 2


def test_build_messages_empty_history_still_has_system():
    messages = build_messages([])
    assert len(messages) == 1
    assert messages[0]["role"] == "system"
