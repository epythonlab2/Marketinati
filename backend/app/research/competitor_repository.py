"""Database operations for project and run competitor observations."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Competitor, ResearchRun

COMPETITOR_STATUSES = frozenset({"active", "inactive", "unknown"})
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _validate_uuid(value: UUID, field_name: str) -> None:
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} must be a UUID.")


def _validate_pagination(limit: int, offset: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError("JSON documents cannot contain non-finite numbers.")
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("JSON document mapping keys must be strings.")
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    raise ValueError(f"Unsupported JSON document value: {type(value).__name__}.")


def _validate_text_list(values: Sequence[str] | None, field_name: str) -> list[str]:
    if values is None:
        return []
    if isinstance(values, (str, bytes)) or not isinstance(values, Sequence):
        raise ValueError(f"{field_name} must be a sequence of non-empty strings.")
    if any(not isinstance(value, str) or not value.strip() for value in values):
        raise ValueError(f"{field_name} must contain only non-empty strings.")
    return [value.strip() for value in values]


async def create_competitor(
    session: AsyncSession,
    *,
    project_id: UUID,
    research_run_id: UUID,
    name: str,
    website_url: str | None = None,
    description: str | None = None,
    geography: str | None = None,
    pricing_summary: str | None = None,
    status: str = "unknown",
    strengths: Sequence[str] | None = None,
    weaknesses: Sequence[str] | None = None,
    metadata_json: Mapping[str, Any] | None = None,
) -> Competitor:
    """Add and flush a competitor after verifying its project/run relationship."""
    _validate_uuid(project_id, "project_id")
    _validate_uuid(research_run_id, "research_run_id")
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 200:
        raise ValueError("name must be a non-empty string of at most 200 characters.")
    if not isinstance(status, str) or status not in COMPETITOR_STATUSES:
        raise ValueError("status is not supported by the competitor model.")
    if website_url is not None:
        if not isinstance(website_url, str) or not website_url.strip():
            raise ValueError("website_url must be a non-empty HTTP or HTTPS URL.")
        parsed = urlparse(website_url.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("website_url must be a valid HTTP or HTTPS URL.")
        website_url = website_url.strip()
    for field_name, value in (
        ("description", description),
        ("pricing_summary", pricing_summary),
    ):
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{field_name} must be a string when provided.")
    if geography is not None and (
        not isinstance(geography, str) or not geography.strip() or len(geography.strip()) > 240
    ):
        raise ValueError("geography must be a non-empty string of at most 240 characters.")
    if metadata_json is not None and not isinstance(metadata_json, Mapping):
        raise ValueError("metadata_json must be a mapping.")
    safe_metadata = _json_safe(dict(metadata_json or {}))
    json.dumps(safe_metadata, allow_nan=False)
    safe_strengths = _validate_text_list(strengths, "strengths")
    safe_weaknesses = _validate_text_list(weaknesses, "weaknesses")

    run = await session.get(ResearchRun, research_run_id)
    if run is None:
        raise ValueError("research_run_id does not exist.")
    if run.project_id != project_id:
        raise ValueError("research_run_id does not belong to project_id.")

    competitor = Competitor(
        project_id=project_id,
        research_run_id=research_run_id,
        name=name.strip(),
        website_url=website_url,
        description=description.strip() if description is not None else None,
        geography=geography.strip() if geography is not None else None,
        pricing_summary=pricing_summary.strip() if pricing_summary is not None else None,
        status=status,
        strengths=safe_strengths,
        weaknesses=safe_weaknesses,
        metadata_json=safe_metadata,
    )
    session.add(competitor)
    await session.flush()
    return competitor


async def get_competitor(session: AsyncSession, competitor_id: UUID) -> Competitor | None:
    """Return one competitor by UUID, or None when it does not exist."""
    _validate_uuid(competitor_id, "competitor_id")
    return await session.get(Competitor, competitor_id)


async def list_competitors(
    session: AsyncSession,
    *,
    project_id: UUID | None = None,
    research_run_id: UUID | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
    status: str | None = None,
) -> list[Competitor]:
    """List competitors within a project, a run, or the intersection of both."""
    _validate_pagination(limit, offset)
    if project_id is None and research_run_id is None:
        raise ValueError("At least one of project_id or research_run_id is required.")
    if project_id is not None:
        _validate_uuid(project_id, "project_id")
    if research_run_id is not None:
        _validate_uuid(research_run_id, "research_run_id")
    if status is not None and (not isinstance(status, str) or status not in COMPETITOR_STATUSES):
        raise ValueError("status is not supported by the competitor model.")

    statement = select(Competitor)
    if project_id is not None:
        statement = statement.where(Competitor.project_id == project_id)
    if research_run_id is not None:
        statement = statement.where(Competitor.research_run_id == research_run_id)
    if status is not None:
        statement = statement.where(Competitor.status == status)
    statement = statement.order_by(Competitor.created_at.desc(), Competitor.id.desc())
    result = await session.scalars(statement.limit(limit).offset(offset))
    return list(result.all())
