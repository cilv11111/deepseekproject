import asyncio
import json
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.deps import get_redis
from app.main import app
from app.models import Conversation, Message, UsageEvent
from app.services import llm as llm_module
from app.services.quota import consume

CHAT_MODEL = "deepseek-flash"
PRO_MODEL = "deepseek-v4-pro"
GENERIC_ERROR = "生成中断，请重新发送"

USAGE = {
    "prompt_tokens": 10,
    "completion_tokens": 2,
    "total_tokens": 12,
    "search_count": 0,
}


def parse_sse(text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        event = None
        data = None
        for line in block.split("\n"):
            if line.startswith("event:"):
                event = line[len("event:"):].strip()
            elif line.startswith("data:"):
                data = line[len("data:"):].strip()
        if event:
            events.append((event, json.loads(data) if data else {}))
    return events


@pytest_asyncio.fixture(loop_scope="session")
async def chat_client(client, redis):
    app.dependency_overrides[get_redis] = lambda: redis
    yield client


@pytest.fixture
def fake_llm(monkeypatch):
    """把上游换成受控生成器，并记录收到的参数。"""
    state: dict = {"captured": {}, "mode": "success"}

    async def fake_stream(*, model, messages, web_search):
        state["captured"].update(model=model, messages=messages, web_search=web_search)
        mode = state["mode"]
        if mode == "success":
            yield {"type": "delta", "text": "你好"}
            yield {"type": "delta", "text": "！"}
            yield {"type": "usage", "usage": dict(USAGE)}
        elif mode == "no_usage":
            yield {"type": "delta", "text": "只有内容"}
        elif mode == "error_mid":
            yield {"type": "delta", "text": "部分"}
            raise RuntimeError("upstream boom")
        elif mode == "error_immediate":
            raise RuntimeError("upstream boom")
        elif mode == "error_event":
            yield {"type": "error", "message": GENERIC_ERROR}

    monkeypatch.setattr(llm_module, "stream_completion", fake_stream)
    return state


async def _make_conversation(client, title: str = "测试") -> Conversation:
    r = await client.post("/api/conversations")
    assert r.status_code == 200
    return r.json()


async def _send(client, conv_id: int, content: str, model: str = CHAT_MODEL, web_search: bool = False):
    return await client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"content": content, "model": model, "web_search": web_search},
    )


async def _clear_debounce(redis, user_id: int) -> None:
    await redis.delete(f"debounce:{user_id}")


async def test_success_flow(chat_client, fake_llm, session, redis, auth_user):
    user_id = auth_user.id  # rollback 后对象会过期，先取出
    conv = await _make_conversation(chat_client)

    r = await _send(chat_client, conv["id"], "你好")

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert [e[0] for e in events] == ["delta", "delta", "done"]
    assert events[0][1]["text"] == "你好"
    assert events[1][1]["text"] == "！"
    assert events[2][1]["usage"]["completion_tokens"] == 2
    assert events[2][1]["quota"]["flash"]["used"] == 1

    # 落库由流式生成器的独立 session 完成；当前 session 处于 REPEATABLE READ
    # 的旧快照，必须先退出事务重新读取，否则看不到新写入的行。
    await session.rollback()
    rows = (await session.scalars(select(Message).order_by(Message.id))).all()
    assert len(rows) == 2
    user_msg, assistant_msg = rows
    assert user_msg.role == "user" and user_msg.content == "你好"
    assert assistant_msg.role == "assistant"
    assert assistant_msg.is_complete is True
    assert assistant_msg.token_count == 2
    assert assistant_msg.model == CHAT_MODEL

    usage_row = await session.scalar(select(UsageEvent))
    assert usage_row is not None
    assert usage_row.model == CHAT_MODEL
    assert usage_row.prompt_tokens == 10
    assert usage_row.completion_tokens == 2
    assert usage_row.search_count == 0
    assert usage_row.user_id == user_id


async def test_model_passed_through(chat_client, fake_llm, auth_user):
    conv = await _make_conversation(chat_client)

    r = await _send(chat_client, conv["id"], "你好", model=PRO_MODEL)

    assert r.status_code == 200
    assert fake_llm["captured"]["model"] == PRO_MODEL


async def test_invalid_model_422(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)

    r = await _send(chat_client, conv["id"], "你好", model="gpt-4")

    assert r.status_code == 422
    assert (await session.scalar(select(func.count()).select_from(Message))) == 0


async def test_web_search_passed_through(chat_client, fake_llm, redis, auth_user):
    conv = await _make_conversation(chat_client)

    await _send(chat_client, conv["id"], "你好", web_search=True)
    assert fake_llm["captured"]["web_search"] is True

    await _clear_debounce(redis, auth_user.id)
    await _send(chat_client, conv["id"], "再来", web_search=False)
    assert fake_llm["captured"]["web_search"] is False


async def test_blank_content_422(chat_client, session, redis, auth_user):
    conv = await _make_conversation(chat_client)

    r = await _send(chat_client, conv["id"], "   ")

    assert r.status_code == 422
    assert (await session.scalar(select(func.count()).select_from(Message))) == 0
    used = await redis.get(f"quota:{auth_user.id}:{_beijing_day()}:flash")
    assert used is None


async def test_empty_content_422(chat_client, session, auth_user):
    conv = await _make_conversation(chat_client)
    r = await _send(chat_client, conv["id"], "")
    assert r.status_code == 422


async def test_long_content_422(chat_client, session, auth_user):
    conv = await _make_conversation(chat_client)

    r = await _send(chat_client, conv["id"], "a" * 8001)

    assert r.status_code == 422
    assert (await session.scalar(select(func.count()).select_from(Message))) == 0


async def test_content_stored_verbatim(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)

    await _send(chat_client, conv["id"], "  你好  ")

    user_msg = await session.scalar(select(Message).where(Message.role == "user"))
    assert user_msg.content == "  你好  "


async def test_quota_exhausted_429(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)
    now = datetime.now(timezone.utc)
    for _ in range(80):
        await consume(redis, auth_user.id, CHAT_MODEL, False, now)

    r = await _send(chat_client, conv["id"], "你好")

    assert r.status_code == 429
    body = r.json()
    assert body["reason"] == "quota"
    assert "Flash" in body["detail"]
    assert (await session.scalar(select(func.count()).select_from(Message))) == 0


async def test_pro_quota_exhausted_429_mentions_v4_pro(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)
    now = datetime.now(timezone.utc)
    for _ in range(50):
        await consume(redis, auth_user.id, PRO_MODEL, False, now)

    r = await _send(chat_client, conv["id"], "你好", model=PRO_MODEL)

    assert r.status_code == 429
    assert r.json()["reason"] == "quota"
    assert "V4-Pro" in r.json()["detail"]


async def test_search_quota_exhausted_429_mentions_web(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)
    now = datetime.now(timezone.utc)
    for _ in range(30):
        await consume(redis, auth_user.id, CHAT_MODEL, True, now)

    r = await _send(chat_client, conv["id"], "你好", web_search=True)

    assert r.status_code == 429
    assert r.json()["reason"] == "quota"
    assert "联网" in r.json()["detail"]


async def test_debounce_429(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)

    first = await _send(chat_client, conv["id"], "第一条")
    assert first.status_code == 200

    second = await _send(chat_client, conv["id"], "第二条")

    assert second.status_code == 429
    assert second.json()["reason"] == "debounce"
    # 第二次未落库：只有第一条 user 消息 + 一条 assistant
    user_msgs = (await session.scalars(select(Message).where(Message.role == "user"))).all()
    assert [m.content for m in user_msgs] == ["第一条"]
    # 也未额外扣额度
    used = await redis.get(f"quota:{auth_user.id}:{_beijing_day()}:flash")
    assert int(used) == 1


async def test_other_users_conversation_404(chat_client, session, auth_user):
    from tests.conftest import create_user, login_as

    other = await create_user(session, email="other-chat@example.com", display_name="别人")
    conv = Conversation(user_id=other.id, title="别人的")
    session.add(conv)
    await session.commit()
    conv_id = conv.id

    login_as(chat_client, auth_user)  # 仍然是 A 的 cookie

    r = await _send(chat_client, conv_id, "你好")

    assert r.status_code == 404


async def test_first_message_sets_title(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)
    assert conv["title"] == "新对话"
    long_text = "这是一段用来测试标题截断的很长的消息内容超过三十个字符了吗"

    await _send(chat_client, conv["id"], long_text)

    stored = await session.get(Conversation, conv["id"])
    assert stored.title == long_text[:30]


async def test_second_message_keeps_title(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)

    await _send(chat_client, conv["id"], "第一条")
    await _clear_debounce(redis, auth_user.id)
    await _send(chat_client, conv["id"], "第二条")

    stored = await session.get(Conversation, conv["id"])
    assert stored.title == "第一条"


async def test_context_limited_to_20(chat_client, fake_llm, session, redis, auth_user):
    conv = await _make_conversation(chat_client)

    # 预置 30 条历史；加上本条共 31 条，但上下文上限 20
    session.add_all(
        [Message(conversation_id=conv["id"], role="user" if i % 2 == 0 else "assistant",
                 content=f"历史{i}") for i in range(30)]
    )
    await session.commit()

    await _send(chat_client, conv["id"], "新问题")

    messages = fake_llm["captured"]["messages"]
    # 上限 20 条历史（含本条），外加注入的 system 提示
    assert len(messages) == 21
    assert messages[0]["role"] == "system"
    assert messages[-1] == {"role": "user", "content": "新问题"}
    # 取的是最近 20 条：最老的几条已被丢弃
    assert all(not m["content"].startswith("历史0") for m in messages[1:2])


async def test_context_includes_all_when_short(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)

    session.add_all([
        Message(conversation_id=conv["id"], role="user", content="历史A"),
        Message(conversation_id=conv["id"], role="assistant", content="历史B"),
    ])
    await session.commit()

    await _send(chat_client, conv["id"], "新问题")

    messages = fake_llm["captured"]["messages"]
    # 首条是注入的系统提示（含当前日期与联网指令），其后才是历史
    assert messages[0]["role"] == "system"
    assert "北京时间" in messages[0]["content"]
    assert messages[1:] == [
        {"role": "user", "content": "历史A"},
        {"role": "assistant", "content": "历史B"},
        {"role": "user", "content": "新问题"},
    ]


async def test_stream_error_partial_persisted(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)
    fake_llm["mode"] = "error_mid"

    r = await _send(chat_client, conv["id"], "你好")

    events = parse_sse(r.text)
    assert events[-1][0] == "error"
    assert events[-1][1]["message"] == GENERIC_ERROR

    await session.rollback()
    assistant = await session.scalar(select(Message).where(Message.role == "assistant"))
    assert assistant is not None
    assert assistant.is_complete is False
    assert assistant.content == "部分"
    assert assistant.token_count is None


async def test_stream_error_no_content_not_persisted(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)
    fake_llm["mode"] = "error_immediate"

    r = await _send(chat_client, conv["id"], "你好")

    assert parse_sse(r.text)[-1][0] == "error"
    await session.rollback()
    assert (await session.scalar(select(func.count()).select_from(Message).where(Message.role == "assistant"))) == 0
    # 但请求本身仍应记一次用量（额度已扣）
    assert (await session.scalar(select(func.count()).select_from(UsageEvent))) == 1


async def test_no_usage_still_done(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)
    fake_llm["mode"] = "no_usage"

    r = await _send(chat_client, conv["id"], "你好")

    events = parse_sse(r.text)
    assert events[-1][0] == "done"
    assert events[-1][1]["usage"] is None

    await session.rollback()
    assistant = await session.scalar(select(Message).where(Message.role == "assistant"))
    assert assistant.token_count is None
    assert assistant.is_complete is True


async def test_llm_error_event_passthrough(chat_client, fake_llm, session, auth_user):
    conv = await _make_conversation(chat_client)
    fake_llm["mode"] = "error_event"

    r = await _send(chat_client, conv["id"], "你好")

    events = parse_sse(r.text)
    assert events == [("error", {"message": GENERIC_ERROR})]
    assert (await session.scalar(select(func.count()).select_from(Message).where(Message.role == "assistant"))) == 0


async def test_error_message_has_no_secret(chat_client, fake_llm, auth_user):
    conv = await _make_conversation(chat_client)
    fake_llm["mode"] = "error_mid"

    r = await _send(chat_client, conv["id"], "你好")

    lowered = r.text.lower()
    assert "sk-" not in lowered
    assert "api_key" not in lowered
    assert "upstream boom" not in r.text


async def test_cancel_persists_partial(session_factory, redis, session, auth_user):
    """客户端断开（CancelledError）：已收内容入库且标记中断，用量仍记录。"""
    from app.routers.chat import _reply_stream
    from tests.conftest import login_as  # noqa: F401  (保持导入一致性)

    conv = await _create_conversation_for_user(session, auth_user.id)

    async def cancelling_stream(*, model, messages, web_search):
        yield {"type": "delta", "text": "部分"}
        raise asyncio.CancelledError()

    import app.services.llm as llm_mod

    original = llm_mod.stream_completion
    llm_mod.stream_completion = cancelling_stream
    try:
        gen = _reply_stream(
            conv_id=conv.id,
            user_id=auth_user.id,
            model=CHAT_MODEL,
            web_search=False,
            context=[{"role": "user", "content": "你好"}],
            session_factory=session_factory,
            redis=redis,
        )
        first = await gen.__anext__()
        assert "delta" in first
        with pytest.raises(asyncio.CancelledError):
            await gen.__anext__()
    finally:
        llm_mod.stream_completion = original

    await session.rollback()
    assistant = await session.scalar(select(Message).where(Message.role == "assistant"))
    assert assistant is not None
    assert assistant.is_complete is False
    assert assistant.content == "部分"
    assert (await session.scalar(select(func.count()).select_from(UsageEvent))) == 1


async def test_generator_exit_persists_as_incomplete(session_factory, redis, session, auth_user):
    """客户端点「停止」时 Starlette 用 aclose()，抛的是 GeneratorExit 而非 CancelledError。

    GeneratorExit 继承自 BaseException，`except Exception` 捕不到，
    若只处理 CancelledError，已收内容会被误存为 is_complete=True。
    """
    import app.services.llm as llm_mod
    from app.routers.chat import _reply_stream

    conv = await _create_conversation_for_user(session, auth_user.id)

    async def slow_stream(*, model, messages, web_search):
        yield {"type": "delta", "text": "第一段"}
        await asyncio.sleep(5)
        yield {"type": "delta", "text": "第二段"}

    original = llm_mod.stream_completion
    llm_mod.stream_completion = slow_stream
    try:
        gen = _reply_stream(
            conv_id=conv.id,
            user_id=auth_user.id,
            model=CHAT_MODEL,
            web_search=False,
            context=[{"role": "user", "content": "你好"}],
            session_factory=session_factory,
            redis=redis,
        )
        await gen.__anext__()          # 收到第一段
        await gen.aclose()             # 模拟客户端断开
    finally:
        llm_mod.stream_completion = original

    await session.rollback()
    assistant = await session.scalar(select(Message).where(Message.role == "assistant"))
    assert assistant is not None
    assert assistant.content == "第一段"
    assert assistant.is_complete is False


async def _create_conversation_for_user(session, user_id: int) -> Conversation:
    conv = Conversation(user_id=user_id, title="取消测试")
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return conv


def _beijing_day() -> str:
    from zoneinfo import ZoneInfo

    return str(datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Shanghai")).date())
