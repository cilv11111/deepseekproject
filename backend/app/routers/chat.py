"""流式聊天接口。

校验顺序严格为：会话归属 404 → 参数 422 → 防抖 429(debounce) → 额度 429(quota)
→ 落库 user 消息 → 构造上下文 → 开始 SSE。
"""

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session, get_session_factory
from app.deps import get_current_user, get_redis
from app.models import Conversation, Message, UsageEvent, User
from app.routers.conversations import DEFAULT_TITLE, get_owned_conversation
from app.services import llm as llm_service
from app.services import quota as quota_service
from app.services.quota import BOOK_FLASH, BOOK_PRO, BOOK_SEARCH

router = APIRouter(prefix="/api/conversations", tags=["chat"])

BEIJING = ZoneInfo("Asia/Shanghai")

DEBOUNCE_KEY_TTL_MS = 1000
MAX_CONTENT_LENGTH = 8000
CONTEXT_LIMIT = 20
TITLE_LENGTH = 30

DEBOUNCE_MESSAGE = "操作太快，请稍后再试"

BOOK_DISPLAY = {
    BOOK_FLASH: "Flash",
    BOOK_PRO: "V4-Pro",
    BOOK_SEARCH: "联网",
}


class SendMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_CONTENT_LENGTH)
    model: str
    web_search: bool = False

    @field_validator("content")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("消息内容不能为空")
        return value

    @field_validator("model")
    @classmethod
    def _allowed_model(cls, value: str) -> str:
        if value not in settings.allowed_models_list:
            raise ValueError("不支持的模型")
        return value


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _too_many(detail: str, reason: str) -> JSONResponse:
    """429 响应体固定含 reason，供前端区分额度耗尽与防抖。"""
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"detail": detail, "reason": reason},
    )


def _debounce_key(user_id: int) -> str:
    return f"debounce:{user_id}"


def _context_from_rows(rows: list[Message]) -> list[dict]:
    return [{"role": row.role, "content": row.content} for row in rows]


async def _persist_reply(
    session_factory: Callable[[], AsyncSession],
    *,
    conv_id: int,
    user_id: int,
    model: str,
    content: str,
    usage: dict | None,
    is_complete: bool,
) -> None:
    """写入 assistant 消息（有内容时）与 usage_events（无条件的每次请求一行）。

    使用独立 session：流式生成器的生命周期可能长于请求依赖的 session。
    """
    async with session_factory() as session:
        if content:
            session.add(
                Message(
                    conversation_id=conv_id,
                    role="assistant",
                    content=content,
                    model=model,
                    token_count=(usage or {}).get("completion_tokens"),
                    is_complete=is_complete,
                )
            )
        session.add(
            UsageEvent(
                user_id=user_id,
                day=datetime.now(timezone.utc).astimezone(BEIJING).date(),
                model=model,
                prompt_tokens=(usage or {}).get("prompt_tokens"),
                completion_tokens=(usage or {}).get("completion_tokens"),
                search_count=int((usage or {}).get("search_count", 0) or 0),
            )
        )
        await session.commit()


async def _reply_stream(
    *,
    conv_id: int,
    user_id: int,
    model: str,
    web_search: bool,
    context: list[dict],
    session_factory: Callable[[], AsyncSession],
    redis: Redis,
) -> AsyncIterator[str]:
    """SSE 生成器。

    四种结局：
    - 正常完成 → 发 done（含 usage 与三本额度快照），assistant 消息 is_complete=True
    - 上游报错 / 收到 error 事件 → 发 error，已收内容按 is_complete=False 入库
    - 客户端断开（CancelledError，任务被 cancel）→ is_complete=False，重抛
    - 客户端断开（GeneratorExit，生成器被 aclose）→ is_complete=False，重抛

    注意：GeneratorExit 继承自 BaseException，`except Exception` 捕不到它，
    必须单独处理，否则用户点「停止」后消息会被误存为「已完成」。
    """
    parts: list[str] = []
    usage: dict | None = None
    outcome = "success"

    try:
        async for event in llm_service.stream_completion(
            model=model, messages=context, web_search=web_search
        ):
            if event["type"] == "delta":
                parts.append(event["text"])
                yield _sse("delta", {"text": event["text"]})
            elif event["type"] == "usage":
                usage = event["usage"]
            elif event["type"] == "error":
                outcome = "error"
                yield _sse("error", {"message": event["message"]})
                break
    except (asyncio.CancelledError, GeneratorExit):
        # 客户端断开：已收内容按「中断」入库，然后必须重抛，不能吞。
        #
        # 关键：任务已处于「取消中」状态，此时 finally 里的普通 await 会立即
        # 再次抛出取消异常，落库等于没做。必须用 shield 把落库包在独立任务里，
        # 让它不受本次取消影响，并在重抛前等待它完成。
        outcome = "cancelled"
        await asyncio.shield(
            _persist_reply(
                session_factory,
                conv_id=conv_id,
                user_id=user_id,
                model=model,
                content="".join(parts),
                usage=usage,
                is_complete=False,
            )
        )
        raise
    except Exception:  # noqa: BLE001 - 上游异常统一转成固定文案
        outcome = "error"
        yield _sse("error", {"message": llm_service.GENERIC_ERROR_MESSAGE})
    finally:
        # 正常结束与上游报错走这里；取消路径已在上面处理过
        if outcome != "cancelled":
            await _persist_reply(
                session_factory,
                conv_id=conv_id,
                user_id=user_id,
                model=model,
                content="".join(parts),
                usage=usage,
                is_complete=(outcome == "success"),
            )

    if outcome != "success":
        return

    snapshot = await quota_service.snapshot(redis, user_id, datetime.now(timezone.utc))
    yield _sse("done", {"usage": usage, "quota": snapshot})


@router.post("/{conv_id}/messages")
async def send_message(
    conv_id: int,
    payload: SendMessageIn,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
    session_factory: Callable[[], AsyncSession] = Depends(get_session_factory),
):
    # 1) 会话归属（非本人或不存在 → 404）
    conv = await get_owned_conversation(session, conv_id, current_user)

    # 2) 防抖：同一用户 1 秒内只允许一次
    acquired = await redis.set(
        _debounce_key(current_user.id), "1", nx=True, px=DEBOUNCE_KEY_TTL_MS
    )
    if acquired is None:
        return _too_many(DEBOUNCE_MESSAGE, "debounce")

    # 3) 额度扣减（三本独立账，任一超限即全部回滚）
    now = datetime.now(timezone.utc)
    result = await quota_service.consume(
        redis, current_user.id, payload.model, payload.web_search, now
    )
    if not result.ok:
        display = BOOK_DISPLAY.get(result.exhausted or "", result.exhausted or "")
        return _too_many(f"今日 {display} 额度已用完，明天 0 点重置", "quota")

    # 4) 落库 user 消息；首条消息设置标题，并刷新 updated_at
    session.add(
        Message(
            conversation_id=conv.id,
            role="user",
            content=payload.content,
            web_search=payload.web_search,
        )
    )
    if conv.title == DEFAULT_TITLE:
        conv.title = payload.content[:TITLE_LENGTH]
    conv.updated_at = now
    await session.commit()

    # 5) 上下文：最近 20 条（含本条），按时间正序
    rows = (
        await session.scalars(
            select(Message)
            .where(Message.conversation_id == conv.id)
            .order_by(Message.id.desc())
            .limit(CONTEXT_LIMIT)
        )
    ).all()
    context = _context_from_rows(list(reversed(rows)))
    # 注入当前日期与联网指令：模型没有可靠的「今天」概念，不注入会编错日期
    context = llm_service.build_messages(context, now)

    return StreamingResponse(
        _reply_stream(
            conv_id=conv.id,
            user_id=current_user.id,
            model=payload.model,
            web_search=payload.web_search,
            context=context,
            session_factory=session_factory,
            redis=redis,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
