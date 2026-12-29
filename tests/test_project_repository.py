"""Tests for project persistence helpers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.models import Project
from backend.app.research.project_repository import (
    create_project,
    get_project,
    list_projects,
)


def test_create_project_trims_name_flushes_and_leaves_transaction_open() -> None:
    session = SimpleNamespace(
        add=Mock(), flush=AsyncMock(), commit=Mock(), rollback=Mock()
    )
    settings = {"region": "East Africa"}

    async def exercise() -> None:
        project = await create_project(
            session,
            name="  Market research  ",
            industry="Retail",
            geography="Ethiopia",
            settings=settings,
        )

        assert isinstance(project, Project)
        assert project.name == "Market research"
        assert project.settings == settings
        session.add.assert_called_once_with(project)
        session.flush.assert_awaited_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"name": "  "}, "name must not be empty"),
        ({"name": "x" * 161}, "name must not exceed 160"),
        ({"status": "deleted"}, "status must be"),
        ({"industry": "x" * 121}, "industry must be"),
        ({"geography": "x" * 241}, "geography must be"),
        ({"settings": []}, "settings must be a mapping"),
    ],
)
def test_create_project_rejects_invalid_values(
    overrides: dict[str, object], message: str
) -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())
    options: dict[str, object] = {"name": "Market research"}
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_project(session, **options)
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_get_project_validates_id_and_returns_session_result() -> None:
    project = Mock(spec=Project)
    session = SimpleNamespace(get=AsyncMock(return_value=project))
    project_id = uuid4()

    async def exercise() -> None:
        assert await get_project(session, project_id) is project
        session.get.assert_awaited_once_with(Project, project_id)

    asyncio.run(exercise())


def test_get_project_rejects_malformed_id_before_query() -> None:
    session = SimpleNamespace(get=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError, match="project_id must be a UUID"):
            await get_project(session, "not-a-uuid")
        session.get.assert_not_awaited()

    asyncio.run(exercise())


def test_list_projects_applies_filters_stable_order_and_pagination() -> None:
    projects = [Mock(spec=Project), Mock(spec=Project)]
    scalars = Mock()
    scalars.all.return_value = projects
    session = SimpleNamespace(scalars=AsyncMock(return_value=scalars))

    async def exercise() -> None:
        result = await list_projects(session, limit=10, offset=20, status="active")

        assert result == projects
        statement = session.scalars.await_args.args[0]
        sql = str(statement)
        assert "projects.status =" in sql
        assert "ORDER BY projects.updated_at DESC, projects.id DESC" in sql
        assert "LIMIT" in sql
        assert "OFFSET" in sql

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("limit", "offset"),
    [(0, 0), (101, 0), (True, 0), (20, -1), (20, True)],
)
def test_list_projects_rejects_unsafe_pagination(limit: int, offset: int) -> None:
    session = SimpleNamespace(scalars=AsyncMock())

    async def exercise() -> None:
        with pytest.raises(ValueError):
            await list_projects(session, limit=limit, offset=offset)
        session.scalars.assert_not_awaited()

    asyncio.run(exercise())
