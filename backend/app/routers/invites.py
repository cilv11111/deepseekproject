"""自助邀请码路由：查询与生成。

每人每天最多生成 DAILY_INVITE_LIMIT 个（北京时间自然日）。
用户只能看到、也只能生成自己的邀请码；他人的不可见、不可改。
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import get_current_user
from app.models import InviteCode, User
from app.schemas import InviteCreateOut, InviteOut
from app.services.invites import count_today_by_creator, generate_code

router = APIRouter(prefix="/api/invites", tags=["invites"])

LIMIT_REACHED_MESSAGE = "今日邀请码生成次数已用完"


@router.get("", response_model=list[InviteOut])
async def list_invites(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[InviteOut]:
    rows = (
        await session.scalars(
            select(InviteCode)
            .where(InviteCode.created_by == current_user.id)
            .order_by(InviteCode.created_at.desc())
        )
    ).all()

    # 批量取使用者昵称（只为已使用的码查一次）
    used_by_ids = {row.used_by for row in rows if row.used_by is not None}
    names: dict[int, str] = {}
    if used_by_ids:
        users = await session.scalars(select(User).where(User.id.in_(used_by_ids)))
        names = {u.id: u.display_name for u in users}

    return [
        InviteOut(
            code=row.code,
            used_by_display_name=names.get(row.used_by) if row.used_by else None,
            used_at=row.used_at,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.post("", response_model=InviteCreateOut)
async def create_invite(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    now = datetime.now(timezone.utc)

    if await count_today_by_creator(session, current_user.id, now) >= settings.daily_invite_limit:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": LIMIT_REACHED_MESSAGE},
        )

    invite = await generate_code(session, current_user.id)
    await session.commit()
    return InviteCreateOut(code=invite.code)
