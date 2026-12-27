"""Async SQLAlchemy engine and request-scoped session management."""

from collections.abc import AsyncIterator
from functools import lru_cache

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from backend.app.core.config import get_settings


def create_database_engine(database_url: str) -> AsyncEngine:
    """Create an async PostgreSQL engine with stale-connection checking."""
    return create_async_engine(database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Return the process-wide database engine."""
    database_url = get_settings().database_url
    if database_url is None:
        raise RuntimeError(
            "DATABASE_URL is not configured. Set it in the local .env file."
        )
    return create_database_engine(database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the shared factory for request-scoped async sessions."""
    return async_sessionmaker(
        bind=get_engine(),
        class_=AsyncSession,
        expire_on_commit=False,
    )


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield a session and always close it after the request."""
    session_factory = get_session_factory()
    async with session_factory() as session:
        yield session


async def dispose_database_engine() -> None:
    """Dispose the engine and clear cached factories during application shutdown."""
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
    get_session_factory.cache_clear()
    get_engine.cache_clear()
