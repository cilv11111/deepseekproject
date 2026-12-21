from app.config import settings


async def test_post_without_origin_403(raw_client):
    r = await raw_client.post(
        "/api/auth/login", json={"email": "a@b.c", "password": "password123"}
    )
    assert r.status_code == 403


async def test_post_with_bad_origin_403(raw_client):
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://evil.example"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 403


async def test_post_with_correct_origin_passes_guard(raw_client):
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": settings.app_origin},
        json={"email": "a@b.c", "password": "password123"},
    )
    # 通过 Origin 守卫后进入业务逻辑；用户不存在 → 401，而不是 403
    assert r.status_code == 401


async def test_health_get_without_origin_200(raw_client):
    r = await raw_client.get("/api/health")
    assert r.status_code == 200


async def test_delete_without_origin_403(raw_client):
    r = await raw_client.delete("/api/conversations/1")
    assert r.status_code == 403


async def test_put_without_origin_403(raw_client):
    r = await raw_client.put("/api/conversations/1", json={})
    assert r.status_code == 403
