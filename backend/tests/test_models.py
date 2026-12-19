from sqlalchemy import func, select

from app.models import Conversation, Message, User


async def test_user_email_roundtrip(session):
    user = User(email="hello@example.com", password_hash="x", display_name="小王")
    session.add(user)
    await session.commit()

    found = await session.scalar(select(User).where(User.email == "hello@example.com"))
    assert found is not None
    assert found.id == user.id
    assert found.display_name == "小王"


async def test_delete_conversation_cascades_messages(session):
    user = User(email="cascade@example.com", password_hash="x", display_name="B")
    session.add(user)
    await session.commit()

    conv = Conversation(user_id=user.id, title="测试会话")
    session.add(conv)
    await session.commit()

    session.add_all(
        [
            Message(conversation_id=conv.id, role="user", content="你好"),
            Message(conversation_id=conv.id, role="assistant", content="你好！"),
        ]
    )
    await session.commit()

    before = await session.scalar(
        select(func.count()).select_from(Message).where(Message.conversation_id == conv.id)
    )
    assert before == 2

    await session.delete(conv)
    await session.commit()

    after = await session.scalar(
        select(func.count()).select_from(Message).where(Message.conversation_id == conv.id)
    )
    assert after == 0
