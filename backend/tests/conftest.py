from collections.abc import AsyncIterator

import httpx
import pytest_asyncio
import redis.asyncio as aioredis
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings
from app.db import Base, get_session, get_session_factory
from app.deps import get_redis
from app.main import app
from app.models import Conversation, InviteCode, Message, UsageEvent, User


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def engine_test():
    engine = create_async_engine(
        settings.test_database_url,
        poolclass=NullPool,
        connect_args={"allow_public_key_retrieval": True},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="session", loop_scope="session")
async def session_factory(engine_test):
    return async_sessionmaker(engine_test, expire_on_commit=False, class_=AsyncSession)


@pytest_asyncio.fixture(loop_scope="session")
async def session(session_factory) -> AsyncIterator[AsyncSession]:
    async with session_factory() as s:
        yield s
    # 清理顺序必须满足外键依赖：
    # messages → conversations → usage_events → invite_codes → users。
    # invite_codes.used_by 与 created_by 都指向 users，且 users 被多表引用，
    # 单条 DELETE 会因外键约束卡住（MySQL 会一直等锁），所以逐表按序删除。
    async with session_factory() as cleanup:
        await cleanup.execute(delete(Message))
        await cleanup.execute(delete(Conversation))
        await cleanup.execute(delete(UsageEvent))
        await cleanup.execute(delete(InviteCode))
        await cleanup.execute(delete(User))
        await cleanup.commit()


@pytest_asyncio.fixture(loop_scope="session")
async def redis() -> AsyncIterator[aioredis.Redis]:
    client = aioredis.from_url(settings.redis_url, decode_responses=True)
    await client.flushdb()
    yield client
    await client.flushdb()
    await client.aclose()


@pytest_asyncio.fixture(loop_scope="session")
async def client(session, session_factory, redis) -> AsyncIterator[httpx.AsyncClient]:
    async def override_get_session():
        yield session

    app.dependency_overrides[get_session] = override_get_session
    # 流式生成器用独立 session 落库，必须指向测试库
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    # Redis 依赖同样指向测试实例（Task 06 起所有聊天相关测试都需要）
    app.dependency_overrides[get_redis] = lambda: redis
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Origin": settings.app_origin},
    ) as c:
        yield c
    app.dependency_overrides.clear()


@pytest_asyncio.fixture(loop_scope="session")
async def raw_client() -> AsyncIterator[httpx.AsyncClient]:
    """不带默认 Origin 的客户端，用于 Origin 守卫测试。"""
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture(loop_scope="session")
async def second_client(session, session_factory, redis) -> AsyncIterator[httpx.AsyncClient]:
    """第二个独立客户端（自带 cookie jar），模拟另一个未登录的用户。"""
    async def override_get_session():
        yield session

    app.dependency_overrides[get_session] = override_get_session
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    app.dependency_overrides[get_redis] = lambda: redis
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={"Origin": settings.app_origin},
    ) as c:
        yield c
    app.dependency_overrides.clear()


async def create_user(session: AsyncSession, email: str = "a@b.c", display_name: str = "A") -> User:
    user = User(email=email, password_hash="x", display_name=display_name)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


def login_as(client: httpx.AsyncClient, user: User) -> None:
    """把该用户的 JWT 写进客户端 cookie，模拟已登录。"""
    from app.services.auth import create_access_token

    token, _ = create_access_token(user.id)
    client.cookies.set("access_token", token)


@pytest_asyncio.fixture(loop_scope="session")
async def auth_user(client, session) -> User:
    """建一个用户并在 client 上登录；返回该 User。"""
    user = await create_user(session, email="auth@example.com", display_name="主用户")
    login_as(client, user)
    return user
