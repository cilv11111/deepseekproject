"""FastAPI 依赖：当前用户、Redis。"""

import redis.asyncio as aioredis
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import User
from app.services.auth import InvalidTokenError, decode_access_token

COOKIE_NAME = "access_token"

_redis_client: aioredis.Redis | None = None


async def get_current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")

    try:
        user_id = decode_access_token(token)
    except InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")

    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")

    return user


async def get_redis(request: Request) -> aioredis.Redis:
    """应用启动时由 lifespan 写入 app.state.redis；测试可覆盖依赖。"""
    client = getattr(request.app.state, "redis", None)
    if client is None:
        raise RuntimeError("Redis 客户端未初始化")
    return client


def init_redis() -> aioredis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None
