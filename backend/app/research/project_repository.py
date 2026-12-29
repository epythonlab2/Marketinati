"""Database operations for research project records."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Project

PROJECT_STATUSES = frozenset({"active", "archived"})
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _validate_pagination(limit: int, offset: int) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_PAGE_SIZE
    ):
        raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")


def _validate_project_id(project_id: UUID) -> None:
    if not isinstance(project_id, UUID):
        raise ValueError("project_id must be a UUID.")


async def create_project(
    session: AsyncSession,
    *,
    name: str,
    description: str | None = None,
    industry: str | None = None,
    geography: str | None = None,
    status: str = "active",
    settings: Mapping[str, Any] | None = None,
) -> Project:
    """Add and flush a project without committing the caller's transaction."""
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Project name must not be empty.")
    name = name.strip()
    if len(name) > 160:
        raise ValueError("Project name must not exceed 160 characters.")
    if not isinstance(status, str) or status not in PROJECT_STATUSES:
        raise ValueError("Project status must be 'active' or 'archived'.")
    if description is not None and not isinstance(description, str):
        raise ValueError("Project description must be a string when provided.")
    if industry is not None and (
        not isinstance(industry, str) or len(industry) > 120
    ):
        raise ValueError("Project industry must be a string of at most 120 characters.")
    if geography is not None and (
        not isinstance(geography, str) or len(geography) > 240
    ):
        raise ValueError("Project geography must be a string of at most 240 characters.")
    if settings is not None and not isinstance(settings, Mapping):
        raise ValueError("Project settings must be a mapping.")

    project = Project(
        name=name,
        description=description,
        industry=industry,
        geography=geography,
        status=status,
        settings=dict(settings or {}),
    )
    session.add(project)
    await session.flush()
    return project


async def get_project(session: AsyncSession, project_id: UUID) -> Project | None:
    """Return one project by UUID, or None when it does not exist."""
    _validate_project_id(project_id)
    return await session.get(Project, project_id)


async def list_projects(
    session: AsyncSession,
    *,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
    status: str | None = None,
) -> list[Project]:
    """Return a stable page ordered by most recently updated project first."""
    _validate_pagination(limit, offset)
    if status is not None and (
        not isinstance(status, str) or status not in PROJECT_STATUSES
    ):
        raise ValueError("Project status must be 'active' or 'archived'.")

    statement = select(Project)
    if status is not None:
        statement = statement.where(Project.status == status)
    statement = statement.order_by(Project.updated_at.desc(), Project.id.desc())
    result = await session.scalars(statement.limit(limit).offset(offset))
    return list(result.all())
