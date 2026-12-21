from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import Conversation, Message
from tests.conftest import create_user


async def test_create_returns_default_title(client, auth_user):
    r = await client.post("/api/conversations")

    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "新对话"
    assert isinstance(body["id"], int)


async def test_create_persists_conversation(client, session, auth_user):
    await client.post("/api/conversations")

    total = await session.scalar(
        select(func.count()).select_from(Conversation).where(Conversation.user_id == auth_user.id)
    )
    assert total == 1


async def test_list_only_own_and_desc(client, session, auth_user):
    other = await create_user(session, email="other@example.com", display_name="别人")

    first = Conversation(user_id=auth_user.id, title="第一个",
                         created_at=datetime.now(timezone.utc) - timedelta(hours=2),
                         updated_at=datetime.now(timezone.utc) - timedelta(hours=2))
    second = Conversation(user_id=auth_user.id, title="第二个",
                          created_at=datetime.now(timezone.utc) - timedelta(hours=1),
                          updated_at=datetime.now(timezone.utc) - timedelta(hours=1))
    foreign = Conversation(user_id=other.id, title="别人的对话")
    session.add_all([first, second, foreign])
    await session.commit()

    body = (await client.get("/api/conversations")).json()

    assert len(body) == 2
    assert [item["title"] for item in body] == ["第二个", "第一个"]


async def test_list_item_shape(client, session, auth_user):
    conv = Conversation(user_id=auth_user.id, title="形状")
    session.add(conv)
    await session.commit()

    body = (await client.get("/api/conversations")).json()
    assert set(body[0].keys()) == {"id", "title", "updated_at"}


async def test_get_own_conversation(client, session, auth_user):
    conv = Conversation(user_id=auth_user.id, title="详情")
    session.add(conv)
    await session.commit()
    conv_id = conv.id

    r = await client.get(f"/api/conversations/{conv_id}")

    assert r.status_code == 200
    body = r.json()
    assert body["id"] == conv_id
    assert body["title"] == "详情"
    assert body["messages"] == []


async def test_get_conversation_messages_shape(client, session, auth_user):
    conv = Conversation(user_id=auth_user.id, title="有消息")
    session.add(conv)
    await session.commit()
    conv_id = conv.id

    session.add_all([
        Message(conversation_id=conv_id, role="user", content="你好", web_search=True),
        Message(conversation_id=conv_id, role="assistant", content="你好！", model="deepseek-flash",
                token_count=3, is_complete=False),
    ])
    await session.commit()

    body = (await client.get(f"/api/conversations/{conv_id}")).json()

    assert len(body["messages"]) == 2
    first, second = body["messages"]
    assert set(first.keys()) == {
        "id", "role", "content", "model", "web_search", "is_complete", "created_at"
    }
    assert first["role"] == "user" and first["web_search"] is True
    assert second["role"] == "assistant" and second["model"] == "deepseek-flash"
    assert second["is_complete"] is False
    assert second["web_search"] is False


async def test_get_other_users_conversation_404(client, session, auth_user):
    other = await create_user(session, email="other2@example.com", display_name="别人2")
    foreign = Conversation(user_id=other.id, title="别人的")
    session.add(foreign)
    await session.commit()
    foreign_id = foreign.id

    r = await client.get(f"/api/conversations/{foreign_id}")

    assert r.status_code == 404
    assert r.json()["detail"] == "对话不存在"


async def test_get_missing_conversation_404(client, auth_user):
    r = await client.get("/api/conversations/999999")
    assert r.status_code == 404


async def test_list_does_not_leak_other_users(client, session, auth_user):
    other = await create_user(session, email="other3@example.com", display_name="别人3")
    session.add(Conversation(user_id=other.id, title="不该出现"))
    await session.commit()

    body = (await client.get("/api/conversations")).json()
    assert body == []


async def test_delete_own_conversation(client, session, auth_user):
    conv = Conversation(user_id=auth_user.id, title="待删除")
    session.add(conv)
    await session.commit()
    conv_id = conv.id

    r = await client.delete(f"/api/conversations/{conv_id}")

    assert r.status_code == 204
    remaining = await session.get(Conversation, conv_id)
    assert remaining is None


async def test_delete_removes_messages(client, session, auth_user):
    conv = Conversation(user_id=auth_user.id, title="带消息")
    session.add(conv)
    await session.commit()
    conv_id = conv.id

    session.add_all([
        Message(conversation_id=conv_id, role="user", content="一"),
        Message(conversation_id=conv_id, role="assistant", content="二"),
    ])
    await session.commit()

    await client.delete(f"/api/conversations/{conv_id}")

    total = await session.scalar(
        select(func.count()).select_from(Message).where(Message.conversation_id == conv_id)
    )
    assert total == 0


async def test_delete_other_users_conversation_404(client, session, auth_user):
    other = await create_user(session, email="other4@example.com", display_name="别人4")
    foreign = Conversation(user_id=other.id, title="别人的")
    session.add(foreign)
    await session.commit()
    foreign_id = foreign.id

    r = await client.delete(f"/api/conversations/{foreign_id}")

    assert r.status_code == 404
    still_there = await session.get(Conversation, foreign_id)
    assert still_there is not None


async def test_delete_missing_conversation_404(client, auth_user):
    r = await client.delete("/api/conversations/999999")
    assert r.status_code == 404


async def test_unauthenticated_401(client):
    assert (await client.get("/api/conversations")).status_code == 401
    assert (await client.post("/api/conversations")).status_code == 401
    assert (await client.get("/api/conversations/1")).status_code == 401
    assert (await client.delete("/api/conversations/1")).status_code == 401
