"""Tests for source persistence helpers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.models import Evidence, Source
from backend.app.research.source_repository import (
    create_source,
    get_source,
    list_sources,
)


def test_create_source_trims_values_flushes_and_leaves_transaction_open() -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock(), commit=Mock(), rollback=Mock())
    project_id = uuid4()

    async def exercise() -> None:
        source = await create_source(
            session,
            project_id=project_id,
            canonical_url=" https://example.com/report ",
            title="  Market report  ",
            publisher="  Example Publisher  ",
            metadata_json={"license": "public"},
        )

        assert isinstance(source, Source)
        assert source.project_id == project_id
        assert source.canonical_url == "https://example.com/report"
        assert source.title == "Market report"
        assert source.publisher == "Example Publisher"
        assert source.fetch_status == "pending"
        assert source.metadata_json == {"license": "public"}
        session.add.assert_called_once_with(source)
        session.flush.assert_awaited_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"project_id": "not-a-uuid"}, "project_id must be a UUID"),
        ({"canonical_url": " "}, "canonical_url must not be empty"),
        ({"canonical_url": "ftp://example.com"}, "valid HTTP or HTTPS"),
        ({"canonical_url": "https://example.com/a path"}, "valid HTTP or HTTPS"),
        ({"title": " "}, "title must be a non-empty string"),
        ({"publisher": "x" * 241}, "publisher must be a non-empty string"),
        ({"source_type": "unknown-kind"}, "source_type is not supported"),
        ({"metadata_json": []}, "metadata_json must be a mapping"),
    ],
)
def test_create_source_rejects_invalid_values(overrides: dict[str, object], message: str) -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())
    options: dict[str, object] = {
        "project_id": uuid4(),
        "canonical_url": "https://example.com",
    }
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_source(session, **options)
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_get_source_validates_id_and_returns_session_result() -> None:
    source = Mock(spec=Source)
    session = SimpleNamespace(get=AsyncMock(return_value=source))
    source_id = uuid4()

    async def exercise() -> None:
        assert await get_source(session, source_id) is source
        session.get.assert_awaited_once_with(Source, source_id)

    asyncio.run(exercise())


def test_get_source_rejects_malformed_id_before_query() -> None:
    session = SimpleNamespace(get=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError, match="source_id must be a UUID"):
            await get_source(session, "not-a-uuid")
        session.get.assert_not_awaited()

    asyncio.run(exercise())


def test_list_sources_requires_scope_and_validates_ids_before_query() -> None:
    session = SimpleNamespace(scalars=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError, match="At least one"):
            await list_sources(session)
        with pytest.raises(ValueError, match="research_run_id must be a UUID"):
            await list_sources(session, research_run_id="bad")
        session.scalars.assert_not_awaited()

    asyncio.run(exercise())


def test_list_sources_by_project_is_stable_and_paginated() -> None:
    sources = [Mock(spec=Source)]
    scalars = Mock()
    scalars.all.return_value = sources
    session = SimpleNamespace(scalars=AsyncMock(return_value=scalars))
    project_id = uuid4()

    async def exercise() -> None:
        result = await list_sources(session, project_id=project_id, limit=5, offset=10)

        assert result == sources
        statement = session.scalars.await_args.args[0]
        sql = str(statement)
        assert "sources.project_id =" in sql
        assert "ORDER BY sources.created_at DESC, sources.id DESC" in sql
        assert "LIMIT" in sql
        assert "OFFSET" in sql

    asyncio.run(exercise())


def test_list_sources_by_research_run_joins_evidence_and_deduplicates() -> None:
    scalars = Mock()
    scalars.all.return_value = []
    session = SimpleNamespace(scalars=AsyncMock(return_value=scalars))
    run_id = uuid4()

    async def exercise() -> None:
        await list_sources(session, research_run_id=run_id)

        statement = session.scalars.await_args.args[0]
        sql = str(statement)
        assert "JOIN evidence" in sql
        assert "evidence.research_run_id =" in sql
        assert "SELECT DISTINCT" in sql
        assert Evidence.__tablename__ in sql

    asyncio.run(exercise())


def test_list_sources_can_intersect_project_and_research_run_scopes() -> None:
    scalars = Mock()
    scalars.all.return_value = []
    session = SimpleNamespace(scalars=AsyncMock(return_value=scalars))

    async def exercise() -> None:
        await list_sources(
            session,
            project_id=uuid4(),
            research_run_id=uuid4(),
        )

        sql = str(session.scalars.await_args.args[0])
        assert "JOIN evidence" in sql
        assert "sources.project_id =" in sql
        assert "evidence.research_run_id =" in sql

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("limit", "offset"),
    [(0, 0), (101, 0), (20, -1), (True, 0)],
)
def test_list_sources_rejects_unsafe_pagination(limit: int, offset: int) -> None:
    session = SimpleNamespace(scalars=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError):
            await list_sources(session, project_id=uuid4(), limit=limit, offset=offset)
        session.scalars.assert_not_awaited()

    asyncio.run(exercise())


def test_create_source_can_record_explicit_terms_review() -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())

    async def exercise() -> None:
        source = await create_source(
            session,
            project_id=uuid4(),
            canonical_url="https://api.worldbank.org/v2",
            terms_reviewed=True,
        )
        assert source.terms_reviewed is True

    asyncio.run(exercise())
