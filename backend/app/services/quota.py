"""每日额度：三本独立账（flash / pro / search），Redis Lua 原子扣减。

账本按用途计，互不抵扣：
- 用 deepseek-flash 发一条消息 → 扣 flash 1 次
- 用 deepseek-v4-pro 发一条消息 → 扣 pro 1 次
- 本条消息开启联网 → 额外扣 search 1 次（与用哪个模型无关）

任一本超限时，把本次已 INCR 的全部 DECR 回滚，保证不会出现「部分扣减」。
"""

import math
from datetime import date, datetime, timezone
from typing import NamedTuple
from zoneinfo import ZoneInfo

from redis.asyncio import Redis

from app.config import settings
from app.services.invites import end_of_today_beijing

BEIJING = ZoneInfo("Asia/Shanghai")

BOOK_FLASH = "flash"
BOOK_PRO = "pro"
BOOK_SEARCH = "search"

PRO_MODEL = "deepseek-v4-pro"

# 成功返回 0；超限返回第几本（1-based），Python 侧据此回滚判定。
# 只回滚已经 INCR 过的键，避免把后面的键减成 -1。
_CONSUME_SCRIPT = """
local n = #KEYS
local ttl = tonumber(ARGV[n + 1])
for i = 1, n do
  local v = redis.call('INCR', KEYS[i])
  if v == 1 then
    redis.call('EXPIRE', KEYS[i], ttl)
  end
  if v > tonumber(ARGV[i]) then
    for j = 1, i do
      redis.call('DECR', KEYS[j])
    end
    return {i}
  end
end
return {0}
"""


class QuotaResult(NamedTuple):
    ok: bool
    exhausted: str | None
    snapshot: dict[str, dict[str, int]]


def _day_key(now_utc: datetime) -> str:
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    return str(now_utc.astimezone(BEIJING).date())


def _ttl_seconds(now_utc: datetime) -> int:
    """到北京次日 00:00 的剩余秒数 + 60 秒余量。"""
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    remaining = (end_of_today_beijing(now_utc) - now_utc).total_seconds()
    return int(math.ceil(remaining)) + 60


def limit_of(book: str) -> int:
    return {
        BOOK_FLASH: settings.daily_limit_flash,
        BOOK_PRO: settings.daily_limit_pro,
        BOOK_SEARCH: settings.daily_limit_search,
    }[book]


def books_for(model: str, web_search: bool) -> list[str]:
    books = [BOOK_PRO if model == PRO_MODEL else BOOK_FLASH]
    if web_search:
        books.append(BOOK_SEARCH)
    return books


def _key(user_id: int, day: str, book: str) -> str:
    return f"quota:{user_id}:{day}:{book}"


async def snapshot(
    redis: Redis, user_id: int, now_utc: datetime
) -> dict[str, dict[str, int]]:
    """只读三本账；不存在的键按 used=0，且不创建键。"""
    day = _day_key(now_utc)
    keys = [_key(user_id, day, book) for book in (BOOK_FLASH, BOOK_PRO, BOOK_SEARCH)]
    values = await redis.mget(*keys)

    result: dict[str, dict[str, int]] = {}
    for book, raw in zip((BOOK_FLASH, BOOK_PRO, BOOK_SEARCH), values):
        limit = limit_of(book)
        used = int(raw or 0)
        result[book] = {
            "limit": limit,
            "used": used,
            "remaining": max(limit - used, 0),
        }
    return result


async def consume(
    redis: Redis,
    user_id: int,
    model: str,
    web_search: bool,
    now_utc: datetime,
) -> QuotaResult:
    """原子扣减本请求需要的账本；任一超限则全部回滚。"""
    day = _day_key(now_utc)
    books = books_for(model, web_search)
    keys = [_key(user_id, day, book) for book in books]
    limits = [limit_of(book) for book in books]

    raw = await redis.eval(
        _CONSUME_SCRIPT,
        len(keys),
        *keys,
        *limits,
        _ttl_seconds(now_utc),
    )

    exceeded_index = int(raw[0])
    exhausted = books[exceeded_index - 1] if exceeded_index > 0 else None
    return QuotaResult(
        ok=exceeded_index == 0,
        exhausted=exhausted,
        snapshot=await snapshot(redis, user_id, now_utc),
    )
