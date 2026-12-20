"""邀请码服务：生成、原子消耗、每日自助生成计数。

本模块不提交事务（除 generate_code 内部的重试外），由调用方控制事务边界，
以便「消耗邀请码 + 创建用户」在同一事务内完成。
"""

import secrets
from datetime import datetime, time, timezone, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import InviteCode

# 去掉易混字符 O / 0 / I / 1
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 12
MAX_GENERATE_RETRIES = 5

BEIJING = ZoneInfo("Asia/Shanghai")

INVALID_CODE_MESSAGE = "邀请码无效或已被使用"


def _generate_raw_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def begin_of_today_beijing(now_utc: datetime) -> datetime:
    """返回北京时间当天 00:00 对应的 UTC 时间点。"""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local = now_utc.astimezone(BEIJING)
    local_midnight = datetime.combine(local.date(), time.min, tzinfo=BEIJING)
    return local_midnight.astimezone(timezone.utc)


def end_of_today_beijing(now_utc: datetime) -> datetime:
    """返回北京时间次日 00:00 对应的 UTC 时间点（额度 TTL 用）。"""
    return begin_of_today_beijing(now_utc) + timedelta(days=1)


async def generate_code(
    session: AsyncSession,
    created_by: int | None,
    note: str | None = None,
) -> InviteCode:
    """生成一个 12 位邀请码。

    码冲突时重试最多 5 次。重试用 SAVEPOINT（begin_nested）而非 session.rollback，
    避免把调用方尚未提交的事务一并回滚（Task 03 的注册流程依赖这一点）。
    生成后不提交，由调用方决定事务边界。
    """
    last_error: IntegrityError | None = None

    for _ in range(MAX_GENERATE_RETRIES):
        invite = InviteCode(
            code=_generate_raw_code(),
            note=note,
            created_by=created_by,
            created_at=datetime.now(timezone.utc),
        )
        try:
            async with session.begin_nested():
                session.add(invite)
                await session.flush()
        except IntegrityError as exc:  # 极小概率的码冲突
            last_error = exc
            continue
        return invite

    raise RuntimeError("邀请码生成失败：连续多次冲突") from last_error


async def consume_code(session: AsyncSession, code: str, user_id: int) -> InviteCode:
    """原子消耗邀请码。

    使用 SELECT ... FOR UPDATE 锁定该行，保证并发下只有一方成功。
    不存在或已被使用均抛同一个 ValueError（避免泄露码是否存在）。
    不提交事务。
    """
    invite = await session.scalar(
        select(InviteCode).where(InviteCode.code == code).with_for_update()
    )

    if invite is None or invite.used_by is not None:
        raise ValueError(INVALID_CODE_MESSAGE)

    invite.used_by = user_id
    invite.used_at = datetime.now(timezone.utc)
    await session.flush()
    return invite


async def count_today_by_creator(
    session: AsyncSession,
    user_id: int,
    now_utc: datetime,
) -> int:
    """统计该用户在「北京时间今天」生成的邀请码数量。"""
    begin = begin_of_today_beijing(now_utc)
    total = await session.scalar(
        select(func.count())
        .select_from(InviteCode)
        .where(InviteCode.created_by == user_id, InviteCode.created_at >= begin)
    )
    return int(total or 0)
