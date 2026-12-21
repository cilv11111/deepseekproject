"""额度查询路由。"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from redis.asyncio import Redis

from app.deps import get_current_user, get_redis
from app.models import User
from app.services.quota import snapshot

router = APIRouter(prefix="/api", tags=["quota"])


@router.get("/quota")
async def get_quota(
    current_user: User = Depends(get_current_user),
    redis: Redis = Depends(get_redis),
) -> dict[str, dict[str, int]]:
    return await snapshot(redis, current_user.id, datetime.now(timezone.utc))
