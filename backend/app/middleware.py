"""Origin 守卫中间件。

开发（Vite proxy）与生产（Nginx 同域反代）都是同源部署，故不启用 CORS；
所有非 GET/HEAD/OPTIONS 请求必须携带与 APP_ORIGIN 一致的 Origin 头。
"""

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.status import HTTP_403_FORBIDDEN

from app.config import settings

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class OriginGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin != settings.app_origin:
                return JSONResponse(
                    status_code=HTTP_403_FORBIDDEN, content={"detail": "请求来源不被允许"}
                )
        return await call_next(request)
