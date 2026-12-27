import asyncio
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.core import database
from backend.app.core.config import get_settings


@pytest.fixture(autouse=True)
def clear_database_caches() -> Iterator[None]:
    get_settings.cache_clear()
    database.get_session_factory.cache_clear()
    database.get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    database.get_session_factory.cache_clear()
    database.get_engine.cache_clear()


def test_database_url_is_loaded_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    expected_url = "postgresql+asyncpg://marketinati:secret@127.0.0.1:5432/marketinati"
    monkeypatch.setenv("DATABASE_URL", expected_url)

    assert get_settings().database_url == expected_url


def test_database_url_rejects_sync_driver(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+psycopg://marketinati:secret@127.0.0.1:5432/marketinati",
    )

    with pytest.raises(ValueError, match=r"postgresql\+asyncpg"):
        get_settings()


def test_engine_and_session_factory_use_async_postgresql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://marketinati:secret@127.0.0.1:5432/marketinati",
    )

    engine = database.get_engine()
    session_factory = database.get_session_factory()

    assert engine.url.drivername == "postgresql+asyncpg"
    assert engine.pool._pre_ping is True
    assert isinstance(session_factory, async_sessionmaker)
    assert session_factory.kw["expire_on_commit"] is False

    asyncio.run(database.dispose_database_engine())


def test_missing_database_url_has_actionable_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: SimpleNamespace(database_url=None),
    )

    with pytest.raises(RuntimeError, match="DATABASE_URL is not configured"):
        database.get_engine()


def test_request_session_is_closed_after_dependency_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeSession:
        pass

    class FakeSessionContext:
        def __init__(self) -> None:
            self.session = FakeSession()
            self.closed = False

        async def __aenter__(self) -> FakeSession:
            return self.session

        async def __aexit__(self, *_: object) -> None:
            self.closed = True

    context = FakeSessionContext()
    with monkeypatch.context() as patch:
        patch.setattr(database, "get_session_factory", lambda: lambda: context)

        async def exercise_dependency() -> None:
            generator = database.get_db_session()
            session = await anext(generator)
            assert session is context.session
            await generator.aclose()
            assert context.closed is True

        asyncio.run(exercise_dependency())
