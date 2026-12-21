from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.deps import COOKIE_NAME
from app.models import InviteCode
from app.services.invites import generate_code
from tests.conftest import create_user, login_as

REGISTER = {
    "email": "invitee@example.com",
    "password": "password123",
    "display_name": "被邀请者",
}


async def test_generate_returns_12_char_code(client, auth_user):
    r = await client.post("/api/invites")

    assert r.status_code == 200
    code = r.json()["code"]
    assert len(code) == 12
    assert set(code) <= set("ABCDEFGHJKLMNPQRSTUVWXYZ23456789")


async def test_generate_persists_with_creator(client, session, auth_user):
    user_id = auth_user.id

    await client.post("/api/invites")

    invite = await session.scalar(select(InviteCode).where(InviteCode.created_by == user_id))
    assert invite is not None
    assert invite.used_by is None


async def test_three_generate_ok_fourth_429(client, auth_user):
    for _ in range(3):
        assert (await client.post("/api/invites")).status_code == 200

    r = await client.post("/api/invites")

    assert r.status_code == 429
    assert r.json()["detail"] == "今日邀请码生成次数已用完"


async def test_list_only_own(client, session, auth_user):
    other = await create_user(session, email="other-inv@example.com", display_name="别人")
    for _ in range(2):
        await generate_code(session, other.id)
    await session.commit()

    await client.post("/api/invites")

    body = (await client.get("/api/invites")).json()
    assert len(body) == 1


async def test_list_empty_when_none(client, auth_user):
    assert (await client.get("/api/invites")).json() == []


async def test_unused_code_has_null_display_name(client, auth_user):
    await client.post("/api/invites")

    item = (await client.get("/api/invites")).json()[0]
    assert item["used_by_display_name"] is None
    assert item["used_at"] is None


async def test_used_code_shows_display_name_without_email(client, second_client, session, auth_user):
    code = (await client.post("/api/invites")).json()["code"]

    # 用另一个未登录的客户端注册，模拟真实的被邀请者
    r = await second_client.post(
        "/api/auth/register", json={**REGISTER, "invite_code": code}
    )
    assert r.status_code == 200

    items = (await client.get("/api/invites")).json()
    assert len(items) == 1
    assert items[0]["code"] == code
    assert items[0]["used_by_display_name"] == REGISTER["display_name"]
    assert items[0]["used_at"] is not None
    # 不得泄露被邀请者邮箱
    assert REGISTER["email"] not in str(items)


async def test_list_item_shape(client, auth_user):
    await client.post("/api/invites")

    item = (await client.get("/api/invites")).json()[0]
    assert set(item.keys()) == {"code", "used_by_display_name", "used_at", "created_at"}


async def test_list_is_desc_by_created(client, session, auth_user):
    user_id = auth_user.id
    base = datetime(2026, 12, 20, 4, 0, tzinfo=timezone.utc)

    session.add_all([
        InviteCode(code="OLERCODE0001", created_by=user_id, created_at=base - timedelta(hours=2)),
        InviteCode(code="NEWERCODE0002", created_by=user_id, created_at=base),
    ])
    await session.commit()

    body = (await client.get("/api/invites")).json()
    assert [item["code"] for item in body] == ["NEWERCODE0002", "OLERCODE0001"]


async def test_generate_counts_toward_real_limit(client, session, auth_user):
    """直接写两个码到库，再生成一个，第四个应被拒。"""
    user_id = auth_user.id
    now = datetime.now(timezone.utc)
    session.add_all([
        InviteCode(code="PRESEED00001", created_by=user_id, created_at=now),
        InviteCode(code="PRESEED00002", created_by=user_id, created_at=now),
    ])
    await session.commit()

    assert (await client.post("/api/invites")).status_code == 200
    assert (await client.post("/api/invites")).status_code == 429


async def test_unauthenticated_401(client, session):
    client.cookies.delete(COOKIE_NAME)

    assert (await client.get("/api/invites")).status_code == 401
    assert (await client.post("/api/invites")).status_code == 401
