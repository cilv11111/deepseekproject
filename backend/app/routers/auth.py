"""认证路由：注册、登录、登出、当前用户。"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.deps import COOKIE_NAME, get_current_user
from app.models import User
from app.schemas import LoginIn, RegisterIn, UserOut
from app.services.auth import create_access_token, hash_password, verify_password
from app.services.invites import INVALID_CODE_MESSAGE, consume_code

router = APIRouter(prefix="/api/auth", tags=["auth"])

LOGIN_FAILED_MESSAGE = "邮箱或密码不正确"


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=settings.jwt_ttl_seconds,
        secure=settings.is_https_origin,
    )


def _login_response(response: Response, user: User) -> UserOut:
    token, _expires_at = create_access_token(user.id)
    _set_auth_cookie(response, token)
    return UserOut(id=user.id, email=user.email, display_name=user.display_name)


@router.post("/register", response_model=UserOut)
async def register(
    payload: RegisterIn,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
    )
    session.add(user)

    try:
        # 先 flush 拿到 user.id，再在同一事务里消耗邀请码
        await session.flush()
        await consume_code(session, payload.invite_code, user.id)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="该邮箱已注册"
        )
    except ValueError:
        await session.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=INVALID_CODE_MESSAGE
        )

    await session.refresh(user)
    return _login_response(response, user)


@router.post("/login", response_model=UserOut)
async def login(
    payload: LoginIn,
    response: Response,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await session.scalar(select(User).where(User.email == payload.email))

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=LOGIN_FAILED_MESSAGE
        )

    return _login_response(response, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout() -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


@router.get("/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut(
        id=current_user.id,
        email=current_user.email,
        display_name=current_user.display_name,
    )
