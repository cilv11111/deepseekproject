from datetime import datetime, timedelta, timezone

import jwt
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import InviteCode, User
from app.services.auth import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
)
from app.services.invites import generate_code

REGISTER_PAYLOAD = {
    "email": "newuser@example.com",
    "password": "password123",
    "display_name": "小明",
}


async def _make_invite(session, created_by: int | None = None, note: str | None = None) -> str:
    invite = await generate_code(session, created_by, note)
    await session.commit()
    return invite.code


async def test_register_success_sets_cookie_and_returns_user(client, session):
    code = await _make_invite(session)

    r = await client.post(
        "/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code}
    )

    assert r.status_code == 200
    body = r.json()
    assert body == {"id": body["id"], "email": "newuser@example.com", "display_name": "小明"}
    assert "access_token" in r.cookies

    set_cookie = r.headers.get("set-cookie", "")
    assert "HttpOnly" in set_cookie
    assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()


async def test_register_response_does_not_include_token(client, session):
    code = await _make_invite(session)

    r = await client.post(
        "/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code}
    )

    assert r.status_code == 200
    assert "access_token" not in r.json()
    assert "token" not in r.json()


async def test_register_consumes_invite_code(client, session):
    code = await _make_invite(session, note="给小明")

    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    invite = await session.scalar(select(InviteCode).where(InviteCode.code == code))
    assert invite is not None
    assert invite.used_by is not None
    assert invite.used_at is not None


async def test_register_duplicate_email_400(client, session):
    code1 = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code1})

    code2 = await _make_invite(session)
    r = await client.post(
        "/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code2}
    )

    assert r.status_code == 400
    assert "邮箱" in r.json()["detail"]


async def test_register_bad_invite_400(client, session):
    r = await client.post(
        "/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": "NOPE"}
    )

    assert r.status_code == 400
    assert r.json()["detail"] == "邀请码无效或已被使用"


async def test_register_used_invite_400(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    r = await client.post(
        "/api/auth/register",
        json={**REGISTER_PAYLOAD, "email": "second@example.com", "invite_code": code},
    )

    assert r.status_code == 400
    assert r.json()["detail"] == "邀请码无效或已被使用"


async def test_register_short_password_422(client, session):
    code = await _make_invite(session)

    r = await client.post(
        "/api/auth/register",
        json={**REGISTER_PAYLOAD, "password": "short", "invite_code": code},
    )

    assert r.status_code == 422


async def test_register_normalizes_email_case(client, session):
    code = await _make_invite(session)

    r = await client.post(
        "/api/auth/register",
        json={**REGISTER_PAYLOAD, "email": "  MiXed@Example.COM  ", "invite_code": code},
    )

    assert r.status_code == 200
    assert r.json()["email"] == "mixed@example.com"


async def test_login_success(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    r = await client.post(
        "/api/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": REGISTER_PAYLOAD["password"]},
    )

    assert r.status_code == 200
    assert r.json()["email"] == REGISTER_PAYLOAD["email"]
    assert "access_token" in r.cookies


async def test_login_wrong_password_and_unknown_email_same_message(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    wrong = await client.post(
        "/api/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": "wrongpassword"},
    )
    unknown = await client.post(
        "/api/auth/login", json={"email": "nobody@example.com", "password": "password123"}
    )

    assert wrong.status_code == 401
    assert unknown.status_code == 401
    assert wrong.json()["detail"] == unknown.json()["detail"] == "邮箱或密码不正确"


async def test_me_without_cookie_401(client):
    r = await client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json()["detail"] == "请先登录"


async def test_me_after_register(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    r = await client.get("/api/auth/me")

    assert r.status_code == 200
    assert r.json()["email"] == REGISTER_PAYLOAD["email"]


async def test_me_tampered_token_401(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    token = client.cookies.get("access_token")
    assert token is not None
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    client.cookies.set("access_token", tampered)

    r = await client.get("/api/auth/me")
    assert r.status_code == 401


async def test_me_expired_token_401(client, session):
    user = User(email="expired@example.com", password_hash="x", display_name="过期")
    session.add(user)
    await session.commit()

    expired = jwt.encode(
        {
            "sub": str(user.id),
            "iat": datetime.now(timezone.utc) - timedelta(days=2),
            "exp": datetime.now(timezone.utc) - timedelta(days=1),
            "jti": "abc",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    client.cookies.set("access_token", expired)

    r = await client.get("/api/auth/me")
    assert r.status_code == 401


async def test_me_token_for_missing_user_401(client, session):
    ghost = jwt.encode(
        {
            "sub": "999999",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
            "jti": "abc",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )
    client.cookies.set("access_token", ghost)

    r = await client.get("/api/auth/me")
    assert r.status_code == 401


async def test_logout_clears_cookie(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    r = await client.post("/api/auth/logout")

    assert r.status_code == 204
    assert client.cookies.get("access_token") in (None, "")


async def test_password_hash_is_not_plaintext(client, session):
    code = await _make_invite(session)
    await client.post("/api/auth/register", json={**REGISTER_PAYLOAD, "invite_code": code})

    user = await session.scalar(
        select(User).where(User.email == REGISTER_PAYLOAD["email"])
    )
    assert user is not None
    assert user.password_hash != REGISTER_PAYLOAD["password"]
    assert user.password_hash.startswith("$argon2")


def test_create_access_token_shape():
    token, expires_at = create_access_token(42)

    decoded = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    assert decoded["sub"] == "42"
    assert "jti" in decoded
    assert expires_at > datetime.now(timezone.utc)


def test_hash_password_verifies():
    hashed = hash_password("password123")
    assert hashed.startswith("$argon2")
    assert hashed != "password123"


def test_decode_rejects_alg_none_forged_token():
    """攻击者用 alg=none 伪造 token 必须被拒（算法白名单）。"""
    forged = jwt.encode(
        {"sub": "7", "iat": 1, "exp": 9_999_999_999, "jti": "x"},
        key=None,
        algorithm="none",
    )
    with pytest.raises(InvalidTokenError):
        decode_access_token(forged)


async def test_me_alg_none_forged_token_401(client):
    forged = jwt.encode(
        {"sub": "1", "iat": 1, "exp": 9_999_999_999, "jti": "x"},
        key=None,
        algorithm="none",
    )
    client.cookies.set("access_token", forged)

    r = await client.get("/api/auth/me")
    assert r.status_code == 401
