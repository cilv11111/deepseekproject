"""对话 CRUD 路由：列表、新建、详情、删除。

所有接口都按「仅本人可见」设计：非本人或不存在一律 404，
不返回 403，避免泄露某个 id 是否存在。
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import get_current_user
from app.models import Conversation, Message, User
from app.schemas import ConversationDetailOut, ConversationOut, MessageOut

router = APIRouter(prefix="/api/conversations", tags=["conversations"])

DEFAULT_TITLE = "新对话"
NOT_FOUND_MESSAGE = "对话不存在"


async def get_owned_conversation(
    session: AsyncSession, conv_id: int, user: User
) -> Conversation:
    """取本人的对话；不存在或属于他人 → 404。Task 06 复用。"""
    conv = await session.scalar(
        select(Conversation).where(
            Conversation.id == conv_id, Conversation.user_id == user.id
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND_MESSAGE)
    return conv


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@router.get("", response_model=list[ConversationOut])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[ConversationOut]:
    rows = await session.scalars(
        select(Conversation)
        .where(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    return [
        ConversationOut(id=c.id, title=c.title, updated_at=c.updated_at)
        for c in rows.all()
    ]


@router.post("", response_model=ConversationOut)
async def create_conversation(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ConversationOut:
    now = _utc_now()
    conv = Conversation(
        user_id=current_user.id,
        title=DEFAULT_TITLE,
        created_at=now,
        updated_at=now,
    )
    session.add(conv)
    await session.commit()
    await session.refresh(conv)
    return ConversationOut(id=conv.id, title=conv.title, updated_at=conv.updated_at)


@router.get("/{conv_id}", response_model=ConversationDetailOut)
async def get_conversation(
    conv_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ConversationDetailOut:
    conv = await get_owned_conversation(session, conv_id, current_user)

    rows = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.id.asc())
    )
    messages = [
        MessageOut(
            id=m.id,
            role=m.role,
            content=m.content,
            model=m.model,
            web_search=m.web_search,
            is_complete=m.is_complete,
            created_at=m.created_at,
        )
        for m in rows.all()
    ]
    return ConversationDetailOut(id=conv.id, title=conv.title, messages=messages)


@router.delete("/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conv_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    conv = await get_owned_conversation(session, conv_id, current_user)
    await session.delete(conv)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
