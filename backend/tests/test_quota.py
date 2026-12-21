from datetime import datetime, timedelta, timezone

import pytest_asyncio
from sqlalchemy import select

from app.deps import get_redis
from app.main import app
from app.models import User
from app.services.quota import consume, snapshot

# 北京时间 12:00，距次日 00:00 还有 12 小时
NOW = datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc)


@pytest_asyncio.fixture(loop_scope="session")
async def client_with_redis(client, redis):
    app.dependency_overrides[get_redis] = lambda: redis
    yield client


async def test_flash_limit_80(redis):
    for _ in range(80):
        r = await consume(redis, 1, "deepseek-flash", False, NOW)
        assert r.ok is True

    r = await consume(redis, 1, "deepseek-flash", False, NOW)
    assert r.ok is False
    assert r.exhausted == "flash"
    assert r.snapshot["flash"]["used"] == 80


async def test_pro_limit_50(redis):
    for _ in range(50):
        assert (await consume(redis, 1, "deepseek-v4-pro", False, NOW)).ok is True

    r = await consume(redis, 1, "deepseek-v4-pro", False, NOW)
    assert r.ok is False
    assert r.exhausted == "pro"
    assert r.snapshot["pro"]["used"] == 50


async def test_search_limit_30(redis):
    for _ in range(30):
        assert (await consume(redis, 1, "deepseek-flash", True, NOW)).ok is True

    r = await consume(redis, 1, "deepseek-flash", True, NOW)
    assert r.ok is False
    assert r.exhausted == "search"


async def test_pro_and_search_are_independent(redis):
    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)

    assert r.ok is True
    assert r.snapshot["pro"]["used"] == 1
    assert r.snapshot["search"]["used"] == 1
    assert r.snapshot["flash"]["used"] == 0


async def test_search_full_rolls_back_pro(redis):
    for _ in range(30):
        await consume(redis, 1, "deepseek-flash", True, NOW)

    before = await snapshot(redis, 1, NOW)
    assert before["pro"]["used"] == 0
    assert before["search"]["used"] == 30

    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)
    after = await snapshot(redis, 1, NOW)

    assert r.ok is False
    assert r.exhausted == "search"
    assert after["pro"]["used"] == 0  # 已回滚
    assert after["search"]["used"] == 30  # 未增加


async def test_pro_full_rolls_back_search(redis):
    for _ in range(50):
        await consume(redis, 1, "deepseek-v4-pro", False, NOW)

    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)
    after = await snapshot(redis, 1, NOW)

    assert r.ok is False
    assert r.exhausted == "pro"
    assert after["pro"]["used"] == 50
    assert after["search"]["used"] == 0  # 未被扣


async def test_rollback_does_not_create_negative_counters(redis):
    """超限回滚后，未被触碰的那本账不得变成 -1。"""
    for _ in range(30):
        await consume(redis, 1, "deepseek-flash", True, NOW)

    r = await consume(redis, 1, "deepseek-v4-pro", True, NOW)
    after = await snapshot(redis, 1, NOW)

    assert r.ok is False
    for book in ("flash", "pro", "search"):
        assert after[book]["used"] >= 0


async def test_day_rollover_resets(redis):
    await consume(redis, 1, "deepseek-flash", False, NOW)

    tomorrow = NOW + timedelta(days=1)
    s = await snapshot(redis, 1, tomorrow)

    assert s["flash"]["used"] == 0
    assert s["pro"]["used"] == 0
    assert s["search"]["used"] == 0


async def test_beijing_day_boundary(redis):
    """北京时间 00:00 前后属于两个不同的账本日。"""
    # 北京 2026-12-19 23:59:59 == UTC 2026-12-19 15:59:59
    before_midnight = datetime(2026, 12, 19, 15, 59, 59, tzinfo=timezone.utc)
    # 北京 2026-12-20 00:00:01 == UTC 2026-12-19 16:00:01
    after_midnight = datetime(2026, 12, 19, 16, 0, 1, tzinfo=timezone.utc)

    await consume(redis, 1, "deepseek-flash", False, before_midnight)
    s_before = await snapshot(redis, 1, before_midnight)
    s_after = await snapshot(redis, 1, after_midnight)

    assert s_before["flash"]["used"] == 1
    assert s_after["flash"]["used"] == 0


async def test_snapshot_does_not_create_keys(redis):
    await snapshot(redis, 99, NOW)

    keys = await redis.keys("quota:99:*")
    assert keys == []


async def test_users_do_not_share_quota(redis):
    await consume(redis, 1, "deepseek-flash", False, NOW)
    await consume(redis, 1, "deepseek-flash", False, NOW)

    s = await snapshot(redis, 2, NOW)
    assert s["flash"]["used"] == 0


async def test_quota_keys_have_ttl(redis):
    await consume(redis, 1, "deepseek-flash", False, NOW)

    keys = await redis.keys("quota:1:*")
    assert len(keys) == 1
    ttl = await redis.ttl(keys[0])
    # 北京次日 00:00 距今 12 小时 + 60 秒余量
    assert 12 * 3600 <= ttl <= 12 * 3600 + 120


async def test_quota_endpoint_returns_three_books(client_with_redis, session, redis):
    user = User(email="quotaapi@example.com", password_hash="x", display_name="额度")
    session.add(user)
    await session.commit()
    user_id = user.id

    await _login(client_with_redis, user_id)

    r = await client_with_redis.get("/api/quota")
    assert r.status_code == 200
    body = r.json()
    assert set(body.keys()) == {"flash", "pro", "search"}
    for book in ("flash", "pro", "search"):
        assert set(body[book].keys()) == {"limit", "used", "remaining"}
    assert body["flash"] == {"limit": 80, "used": 0, "remaining": 80}
    assert body["pro"] == {"limit": 50, "used": 0, "remaining": 50}
    assert body["search"] == {"limit": 30, "used": 0, "remaining": 30}


async def test_quota_endpoint_reflects_consumed_amount(client_with_redis, session, redis):
    user = User(email="quotaapi2@example.com", password_hash="x", display_name="额度2")
    session.add(user)
    await session.commit()
    user_id = user.id

    today = datetime.now(timezone.utc)
    await consume(redis, user_id, "deepseek-v4-pro", True, today)
    await _login(client_with_redis, user_id)

    body = (await client_with_redis.get("/api/quota")).json()
    assert body["pro"]["used"] == 1
    assert body["pro"]["remaining"] == 49
    assert body["search"]["used"] == 1
    assert body["search"]["remaining"] == 29


async def test_quota_endpoint_requires_login(client_with_redis):
    r = await client_with_redis.get("/api/quota")
    assert r.status_code == 401


async def _login(client, user_id: int) -> None:
    from app.services.auth import create_access_token

    token, _ = create_access_token(user_id)
    client.cookies.set("access_token", token)
