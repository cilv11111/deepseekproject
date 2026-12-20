from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import InviteCode, User
from app.services.invites import consume_code, count_today_by_creator, generate_code


async def test_generate_code_length_and_creator(session):
    invite = await generate_code(session, None, "给小王")
    await session.commit()

    assert len(invite.code) == 12
    assert invite.created_by is None
    assert invite.note == "给小王"


async def test_generate_code_with_creator(session):
    user = User(email="creator@example.com", password_hash="x", display_name="创建者")
    session.add(user)
    await session.commit()

    invite = await generate_code(session, user.id)
    await session.commit()

    assert invite.created_by == user.id


async def test_generate_code_alphabet_has_no_ambiguous_chars(session):
    invite = await generate_code(session, None)
    await session.commit()

    assert not set(invite.code) & set("O0I1")


async def test_consume_code_twice_fails(session):
    u1 = User(email="a@b.c", password_hash="x", display_name="A")
    u2 = User(email="d@e.f", password_hash="x", display_name="B")
    session.add_all([u1, u2])
    await session.commit()

    invite = await generate_code(session, None)
    await session.commit()

    await consume_code(session, invite.code, u1.id)
    await session.commit()

    with pytest.raises(ValueError, match="已被使用"):
        await consume_code(session, invite.code, u2.id)


async def test_consume_code_marks_used_by_and_used_at(session):
    user = User(email="used@example.com", password_hash="x", display_name="使用者")
    session.add(user)
    await session.commit()

    invite = await generate_code(session, None)
    await session.commit()

    before = datetime.now(timezone.utc)
    consumed = await consume_code(session, invite.code, user.id)
    await session.commit()

    assert consumed.used_by == user.id
    assert consumed.used_at is not None
    assert consumed.used_at.replace(tzinfo=timezone.utc) >= before


async def test_consume_unknown_code_fails(session):
    with pytest.raises(ValueError, match="无效"):
        await consume_code(session, "NOT-A-CODE", 1)


async def test_consume_code_does_not_commit(session):
    """consume_code 不自行提交，由调用方决定事务边界。"""
    user = User(email="nocommit@example.com", password_hash="x", display_name="C")
    session.add(user)
    await session.commit()

    invite = await generate_code(session, None)
    await session.commit()

    # rollback 会让已加载对象过期，先取出值，避免之后触发懒加载
    code = invite.code
    user_id = user.id

    await consume_code(session, code, user_id)
    await session.rollback()

    fresh = await session.scalar(select(InviteCode).where(InviteCode.code == code))
    assert fresh is not None
    assert fresh.used_by is None


async def test_count_today_excludes_yesterday(session):
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

    owner = User(email="count1@example.com", password_hash="x", display_name="计数1")
    session.add(owner)
    await session.commit()
    owner_id = owner.id

    old = InviteCode(
        code="OLDOLDOLDOLD",
        created_by=owner_id,
        created_at=now - timedelta(days=2),
    )
    session.add(old)
    await session.commit()

    assert await count_today_by_creator(session, owner_id, now) == 0


async def test_count_today_includes_today(session):
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

    owner = User(email="count2@example.com", password_hash="x", display_name="计数2")
    other = User(email="count3@example.com", password_hash="x", display_name="计数3")
    session.add_all([owner, other])
    await session.commit()
    owner_id, other_id = owner.id, other.id

    session.add_all(
        [
            InviteCode(code="TODAYCODE001", created_by=owner_id, created_at=now - timedelta(hours=1)),
            InviteCode(code="TODAYCODE002", created_by=owner_id, created_at=now - timedelta(hours=2)),
            InviteCode(code="OTHERUSER0001", created_by=other_id, created_at=now - timedelta(hours=1)),
        ]
    )
    await session.commit()

    assert await count_today_by_creator(session, owner_id, now) == 2


async def test_count_today_boundary_at_beijing_midnight(session):
    """北京时间 00:00 是分界：前一刻算前一天，后一刻算当天。"""
    # 北京 2026-12-19 00:00 == UTC 2026-12-18 16:00
    just_before = datetime(2026, 12, 18, 15, 59, 59, tzinfo=timezone.utc)
    just_after = datetime(2026, 12, 18, 16, 0, 1, tzinfo=timezone.utc)
    now = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)

    owner = User(email="count4@example.com", password_hash="x", display_name="计数4")
    session.add(owner)
    await session.commit()
    owner_id = owner.id

    session.add_all(
        [
            InviteCode(code="BEFOREMIDNIGHT", created_by=owner_id, created_at=just_before),
            InviteCode(code="AFTERMIDNIGHT1", created_by=owner_id, created_at=just_after),
        ]
    )
    await session.commit()

    assert await count_today_by_creator(session, owner_id, now) == 1
