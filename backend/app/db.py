from collections.abc import AsyncIterator, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# MySQL 8 默认使用 caching_sha2_password；本地开发走非 TLS 连接，
# 需要允许客户端取服务端公钥，否则认证失败。
CONNECT_ARGS = {"allow_public_key_retrieval": True}


class Base(DeclarativeBase):
    pass


engine = create_async_engine(
    settings.database_url, pool_pre_ping=True, connect_args=CONNECT_ARGS
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


def get_session_factory() -> Callable[[], AsyncSession]:
    """供流式生成器使用：生命周期长于请求依赖，需要自己开 session。

    测试通过 dependency_overrides 指向测试库的 factory。
    """
    return SessionLocal
