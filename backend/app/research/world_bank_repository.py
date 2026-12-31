"""Persistence helpers for source retrieval attempt audit records."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import SourceFetchAttempt


async def create_fetch_attempt(
    session: AsyncSession,
    *,
    source_id: UUID,
    research_run_id: UUID,
    country_code: str,
    indicator_code: str,
    start_year: int,
    end_year: int,
) -> SourceFetchAttempt:
    """Create and flush a started attempt without committing the caller's transaction."""
    attempt = SourceFetchAttempt(
        source_id=source_id,
        research_run_id=research_run_id,
        adapter_id="world_bank_indicators_v2",
        country_code=country_code,
        indicator_code=indicator_code,
        start_year=start_year,
        end_year=end_year,
        status="started",
        attempt_count=0,
        result_count=0,
        metadata_json={},
    )
    session.add(attempt)
    await session.flush()
    return attempt


async def finish_fetch_attempt(
    session: AsyncSession,
    attempt: SourceFetchAttempt,
    *,
    status: str,
    attempt_count: int,
    result_count: int = 0,
    http_status: int | None = None,
    error_code: str | None = None,
    request_url: str | None = None,
    metadata_json: dict[str, Any] | None = None,
) -> SourceFetchAttempt:
    """Record the terminal outcome of a retrieval attempt."""
    allowed = {"success", "empty", "unavailable", "rate_limited", "invalid", "blocked", "failed"}
    if status not in allowed:
        raise ValueError("Unsupported terminal fetch-attempt status.")
    if isinstance(attempt_count, bool) or not isinstance(attempt_count, int) or attempt_count < 0:
        raise ValueError("attempt_count must be a non-negative integer.")
    if isinstance(result_count, bool) or not isinstance(result_count, int) or result_count < 0:
        raise ValueError("result_count must be a non-negative integer.")
    attempt.status = status
    attempt.attempt_count = attempt_count
    attempt.result_count = result_count
    attempt.http_status = http_status
    attempt.error_code = error_code
    attempt.request_url = request_url
    attempt.metadata_json = dict(metadata_json or {})
    attempt.completed_at = datetime.now(UTC)
    await session.flush()
    return attempt


async def list_fetch_attempts(
    session: AsyncSession, *, source_id: UUID, limit: int = 20
) -> list[SourceFetchAttempt]:
    """Return recent attempts for one source with a strict page-size limit."""
    if not isinstance(source_id, UUID):
        raise ValueError("source_id must be a UUID.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100.")
    result = await session.scalars(
        select(SourceFetchAttempt)
        .where(SourceFetchAttempt.source_id == source_id)
        .order_by(SourceFetchAttempt.created_at.desc(), SourceFetchAttempt.id.desc())
        .limit(limit)
    )
    return list(result.all())
