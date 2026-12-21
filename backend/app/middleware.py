"""Origin 守卫中间件。

开发（Vite proxy）与生产（Nginx 同域反代）都是同源部署，故不启用 CORS。
所有非 GET/HEAD/OPTIONS 请求必须满足以下任一条件：

1. Origin 的主机名与请求实际到达的 Host 一致 —— CSRF 防护的实质是
   「来源与本服务同源」，而不是「来源等于某个写死的字符串」。
   这样公网 IP 变化（按量实例重启）或将来换域名都自动适配。
2. Origin 等于 APP_ORIGIN 配置的全量 URL —— 可选白名单，
   用于 Host 被反向代理/CDN 改写、无法直接比对的场景。

比对主机时忽略协议（http/https）与端口：http://1.2.3.4:80 与
http://1.2.3.4 视为同源。
"""

from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.status import HTTP_403_FORBIDDEN

from app.config import settings

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _host_of(url: str) -> str | None:
    """从完整 URL 取主机名；解析失败返回 None。"""
    try:
        host = urlsplit(url).hostname
    except ValueError:
        return None
    return host.lower() if host else None


def _origin_is_bare(origin: str) -> bool:
    """Origin 按规范只能是「scheme + host（+ 端口）」，不带路径、查询或片段。

    带路径的 Origin 不是浏览器会发出的形式，一律视为不可信。
    """
    try:
        parts = urlsplit(origin)
    except ValueError:
        return False
    return bool(parts.scheme and parts.hostname) and not (parts.path or parts.query or parts.fragment)


def _origin_allowed(origin: str | None, host_header: str | None) -> bool:
    if origin is None:
        return False

    # 1) APP_ORIGIN 白名单（完整 URL 比对）
    configured = settings.app_origin.strip()
    if configured and origin == configured:
        return True

    # 2) 同 Host 比对（只接受规范形式的 Origin）
    if not _origin_is_bare(origin):
        return False

    if host_header:
        # Host 头可能带端口（1.2.3.4:80），取主机名部分
        request_host = host_header.split(":", 1)[0].strip().lower()
        origin_host = _host_of(origin)
        if origin_host and request_host and origin_host == request_host:
            return True

    return False


class OriginGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            host = request.headers.get("host")
            if not _origin_allowed(origin, host):
                return JSONResponse(
                    status_code=HTTP_403_FORBIDDEN, content={"detail": "请求来源不被允许"}
                )
        return await call_next(request)
