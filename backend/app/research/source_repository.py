"""Database operations for registered research sources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Evidence, Source

SOURCE_TYPES = frozenset({"website", "news", "government", "dataset", "social", "report", "other"})
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _validate_pagination(limit: int, offset: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")


def _validate_uuid(value: UUID, field_name: str) -> None:
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} must be a UUID.")


def _validate_optional_text(
    value: str | None, field_name: str, max_length: int | None = None
) -> None:
    if value is not None and (
        not isinstance(value, str)
        or not value.strip()
        or (max_length is not None and len(value) > max_length)
    ):
        limit = f" of at most {max_length} characters" if max_length is not None else ""
        raise ValueError(f"{field_name} must be a non-empty string{limit}.")


async def create_source(
    session: AsyncSession,
    *,
    project_id: UUID,
    canonical_url: str,
    title: str | None = None,
    publisher: str | None = None,
    source_type: str = "website",
    metadata_json: Mapping[str, Any] | None = None,
    terms_reviewed: bool = False,
) -> Source:
    """Add and flush a source without committing the caller's transaction."""
    _validate_uuid(project_id, "project_id")
    if not isinstance(canonical_url, str) or not canonical_url.strip():
        raise ValueError("canonical_url must not be empty.")
    canonical_url = canonical_url.strip()
    parsed_url = urlparse(canonical_url)
    if (
        parsed_url.scheme not in {"http", "https"}
        or not parsed_url.hostname
        or any(character.isspace() for character in canonical_url)
    ):
        raise ValueError("canonical_url must be a valid HTTP or HTTPS URL.")
    _validate_optional_text(title, "title")
    _validate_optional_text(publisher, "publisher", 240)
    if not isinstance(source_type, str) or source_type not in SOURCE_TYPES:
        raise ValueError("source_type is not supported by the source model.")
    if metadata_json is not None and not isinstance(metadata_json, Mapping):
        raise ValueError("metadata_json must be a mapping.")
    if not isinstance(terms_reviewed, bool):
        raise ValueError("terms_reviewed must be a boolean.")

    source = Source(
        project_id=project_id,
        canonical_url=canonical_url,
        title=title.strip() if title is not None else None,
        publisher=publisher.strip() if publisher is not None else None,
        source_type=source_type,
        fetch_status="pending",
        metadata_json=dict(metadata_json or {}),
        terms_reviewed=terms_reviewed,
    )
    session.add(source)
    await session.flush()
    return source


async def get_source(session: AsyncSession, source_id: UUID) -> Source | None:
    """Return one source by UUID, or None when it does not exist."""
    _validate_uuid(source_id, "source_id")
    return await session.get(Source, source_id)


async def list_sources(
    session: AsyncSession,
    *,
    project_id: UUID | None = None,
    research_run_id: UUID | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
) -> list[Source]:
    """List sources by project and/or evidence-bearing research run.

    At least one scope is required. When both are supplied, both filters apply.
    A research-run scope includes sources referenced by evidence in that run.
    """
    _validate_pagination(limit, offset)
    if project_id is None and research_run_id is None:
        raise ValueError("At least one of project_id or research_run_id is required.")
    if project_id is not None:
        _validate_uuid(project_id, "project_id")
    if research_run_id is not None:
        _validate_uuid(research_run_id, "research_run_id")

    statement = select(Source)
    if research_run_id is not None:
        statement = statement.join(Evidence, Evidence.source_id == Source.id).where(
            Evidence.research_run_id == research_run_id
        )
    if project_id is not None:
        statement = statement.where(Source.project_id == project_id)
    statement = statement.distinct().order_by(Source.created_at.desc(), Source.id.desc())
    result = await session.scalars(statement.limit(limit).offset(offset))
    return list(result.all())
