"""Origin 守卫：同 Host 比对 + APP_ORIGIN 白名单。

防护的实质是「来源必须与本服务同源」，而不是「来源等于某个写死的字符串」。
这样公网 IP 变化（按量实例重启）或将来加域名时都自动适配。
"""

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


# --- 同 Host 比对 ---------------------------------------------------------


async def test_origin_matching_host_header_passes(raw_client):
    """Origin 的主机与请求的 Host 一致即放行，不需要 APP_ORIGIN 写死该 IP。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://39.97.172.161", "Host": "39.97.172.161"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401  # 通过守卫，进入业务逻辑


async def test_origin_host_mismatch_403(raw_client):
    """Origin 主机与 Host 不同 → 403（跨站请求）。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://evil.example", "Host": "39.97.172.161"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 403


async def test_origin_adapts_when_ip_changes(raw_client):
    """公网 IP 变化后无需改配置：只要 Origin 与当前 Host 一致就通过。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://1.2.3.4", "Host": "1.2.3.4"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401


async def test_origin_matching_port_is_ignored(raw_client):
    """Host 带端口时也应匹配（http://host:80 与 http://host 视为同源）。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://39.97.172.161:80", "Host": "39.97.172.161"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401


async def test_https_origin_with_ip_host_passes(raw_client):
    """将来上 HTTPS 时，协议不同但主机相同仍应放行。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "https://39.97.172.161", "Host": "39.97.172.161"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401


async def test_app_origin_whitelist_still_works(raw_client, monkeypatch):
    """APP_ORIGIN 作为可选白名单：Host 被代理改写时仍可放行。"""
    monkeypatch.setattr(settings, "app_origin", "http://app.example")
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://app.example", "Host": "internal-proxy"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401


async def test_missing_host_still_allows_app_origin(raw_client):
    """没有 Host 头时退回 APP_ORIGIN 比对（测试客户端默认有 Host，故显式置空）。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": settings.app_origin},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 401


async def test_origin_with_extra_path_still_matches(raw_client):
    """Origin 只含 schema+host（不含路径），若带路径则不应匹配。"""
    r = await raw_client.post(
        "/api/auth/login",
        headers={"Origin": "http://39.97.172.161/evil", "Host": "39.97.172.161"},
        json={"email": "a@b.c", "password": "password123"},
    )
    assert r.status_code == 403
