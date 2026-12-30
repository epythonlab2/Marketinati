"""Tests for competitor persistence helpers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.models import Competitor, ResearchRun
from backend.app.research.competitor_repository import (
    create_competitor,
    get_competitor,
    list_competitors,
)


def test_create_competitor_validates_relationship_and_flushes() -> None:
    project_id, run_id = uuid4(), uuid4()
    run = Mock(spec=ResearchRun)
    run.project_id = project_id
    session = SimpleNamespace(
        get=AsyncMock(return_value=run),
        add=Mock(),
        flush=AsyncMock(),
        commit=Mock(),
        rollback=Mock(),
    )

    async def exercise() -> None:
        competitor = await create_competitor(
            session,
            project_id=project_id,
            research_run_id=run_id,
            name="  Example Co  ",
            website_url="https://example.com",
            strengths=["  Low price  "],
            weaknesses=["Limited coverage"],
            metadata_json={"observed": True},
        )
        assert isinstance(competitor, Competitor)
        assert competitor.name == "Example Co"
        assert competitor.strengths == ["Low price"]
        assert competitor.weaknesses == ["Limited coverage"]
        session.add.assert_called_once_with(competitor)
        session.flush.assert_awaited_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    asyncio.run(exercise())


def test_create_competitor_rejects_missing_or_mismatched_run() -> None:
    project_id, run_id = uuid4(), uuid4()
    session = SimpleNamespace(get=AsyncMock(return_value=None), add=Mock(), flush=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError, match="does not exist"):
            await create_competitor(
                session, project_id=project_id, research_run_id=run_id, name="Competitor"
            )
        run = Mock(spec=ResearchRun)
        run.project_id = uuid4()
        session.get.return_value = run
        with pytest.raises(ValueError, match="does not belong"):
            await create_competitor(
                session, project_id=project_id, research_run_id=run_id, name="Competitor"
            )
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"project_id": "bad"}, "project_id must be a UUID"),
        ({"name": " "}, "name must be a non-empty string"),
        ({"name": "x" * 201}, "name must be a non-empty string"),
        ({"status": "pending"}, "status is not supported"),
        ({"website_url": "ftp://example.com"}, "valid HTTP or HTTPS"),
        ({"geography": "x" * 241}, "geography must be"),
        ({"strengths": [""]}, "strengths must contain"),
        ({"metadata_json": []}, "metadata_json must be a mapping"),
        ({"metadata_json": {"value": float("inf")}}, "non-finite"),
    ],
)
def test_create_competitor_rejects_invalid_values(
    overrides: dict[str, object], message: str
) -> None:
    session = SimpleNamespace(get=AsyncMock(), add=Mock(), flush=AsyncMock())
    options: dict[str, object] = {
        "project_id": uuid4(),
        "research_run_id": uuid4(),
        "name": "Competitor",
    }
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_competitor(session, **options)
        session.get.assert_not_awaited()
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_get_competitor_and_list_competitors() -> None:
    competitor = Mock(spec=Competitor)
    scalars = Mock()
    scalars.all.return_value = [competitor]
    session = SimpleNamespace(
        get=AsyncMock(return_value=competitor), scalars=AsyncMock(return_value=scalars)
    )
    competitor_id, project_id, run_id = uuid4(), uuid4(), uuid4()

    async def exercise() -> None:
        assert await get_competitor(session, competitor_id) is competitor
        assert await list_competitors(
            session,
            project_id=project_id,
            research_run_id=run_id,
            status="active",
            limit=5,
            offset=10,
        ) == [competitor]
        sql = str(session.scalars.await_args.args[0])
        assert "competitors.project_id =" in sql
        assert "competitors.research_run_id =" in sql
        assert "competitors.status =" in sql
        assert "ORDER BY competitors.created_at DESC, competitors.id DESC" in sql
        assert "LIMIT" in sql and "OFFSET" in sql

    asyncio.run(exercise())


def test_list_competitors_requires_scope() -> None:
    session = SimpleNamespace(scalars=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError, match="At least one"):
            await list_competitors(session)
        session.scalars.assert_not_awaited()

    asyncio.run(exercise())
