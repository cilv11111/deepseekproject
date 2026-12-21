"""Pydantic 请求/响应模型。"""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=60)
    invite_code: str = Field(min_length=1, max_length=32)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("display_name")
    @classmethod
    def _strip_display_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("昵称不能为空")
        return stripped


class LoginIn(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    model: str | None
    web_search: bool
    is_complete: bool
    created_at: datetime


class ConversationOut(BaseModel):
    id: int
    title: str
    updated_at: datetime


class ConversationDetailOut(BaseModel):
    id: int
    title: str
    messages: list[MessageOut]


class InviteOut(BaseModel):
    code: str
    used_by_display_name: str | None
    used_at: datetime | None
    created_at: datetime


class InviteCreateOut(BaseModel):
    code: str
