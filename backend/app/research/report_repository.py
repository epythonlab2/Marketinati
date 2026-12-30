"""Database operations for structured research reports."""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import datetime
from math import isfinite
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Report

REPORT_STATUSES = frozenset({"draft", "ready", "failed"})
REPORT_FORMATS = frozenset({"json", "markdown"})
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
            raise ValueError("Report content cannot contain non-finite numbers.")
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("Report content mapping keys must be strings.")
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    raise ValueError(f"Unsupported report content value: {type(value).__name__}.")


async def create_report(
    session: AsyncSession,
    *,
    research_run_id: UUID,
    title: str,
    status: str = "draft",
    format: str = "json",
    content: Mapping[str, Any] | None = None,
    generated_at: datetime | None = None,
) -> Report:
    """Add and flush a report without committing the caller's transaction."""
    _validate_uuid(research_run_id, "research_run_id")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 240:
        raise ValueError("title must be a non-empty string of at most 240 characters.")
    if not isinstance(status, str) or status not in REPORT_STATUSES:
        raise ValueError("status is not supported by the report model.")
    if not isinstance(format, str) or format not in REPORT_FORMATS:
        raise ValueError("format must be json or markdown.")
    if content is not None and not isinstance(content, Mapping):
        raise ValueError("content must be a mapping.")
    safe_content = _json_safe(dict(content or {}))
    json.dumps(safe_content, allow_nan=False)
    if generated_at is not None and (
        not isinstance(generated_at, datetime)
        or generated_at.tzinfo is None
        or generated_at.utcoffset() is None
    ):
        raise ValueError("generated_at must be a timezone-aware datetime.")

    report = Report(
        research_run_id=research_run_id,
        title=title.strip(),
        status=status,
        format=format,
        content=safe_content,
        generated_at=generated_at,
    )
    session.add(report)
    await session.flush()
    return report


async def get_report(session: AsyncSession, report_id: UUID) -> Report | None:
    """Return one report by UUID, or None when it does not exist."""
    _validate_uuid(report_id, "report_id")
    return await session.get(Report, report_id)


async def list_reports(
    session: AsyncSession,
    *,
    research_run_id: UUID,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
    status: str | None = None,
    format: str | None = None,
) -> list[Report]:
    """Return a stable, bounded page of reports for one research run."""
    _validate_uuid(research_run_id, "research_run_id")
    _validate_pagination(limit, offset)
    if status is not None and (not isinstance(status, str) or status not in REPORT_STATUSES):
        raise ValueError("status is not supported by the report model.")
    if format is not None and (not isinstance(format, str) or format not in REPORT_FORMATS):
        raise ValueError("format must be json or markdown.")

    statement = select(Report).where(Report.research_run_id == research_run_id)
    if status is not None:
        statement = statement.where(Report.status == status)
    if format is not None:
        statement = statement.where(Report.format == format)
    statement = statement.order_by(Report.created_at.desc(), Report.id.desc())
    result = await session.scalars(statement.limit(limit).offset(offset))
    return list(result.all())
