"""Persistence helpers for Wikidata retrieval audit attempts."""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import WikidataFetchAttempt


async def create_wikidata_attempt(
    session: AsyncSession, *, source_id: UUID, research_run_id: UUID, search_term: str
) -> WikidataFetchAttempt:
    attempt = WikidataFetchAttempt(
        source_id=source_id,
        research_run_id=research_run_id,
        search_term=search_term,
        status="started",
    )
    session.add(attempt)
    await session.flush()
    return attempt


async def finish_wikidata_attempt(
    session: AsyncSession,
    attempt: WikidataFetchAttempt,
    *,
    status: str,
    request_count: int,
    result_count: int = 0,
    http_status: int | None = None,
    error_code: str | None = None,
    request_url: str | None = None,
    metadata_json: dict[str, Any] | None = None,
) -> WikidataFetchAttempt:
    if status not in {
        "success",
        "empty",
        "unavailable",
        "rate_limited",
        "invalid",
        "blocked",
        "failed",
    }:
        raise ValueError("Unsupported Wikidata attempt status.")
    if isinstance(request_count, bool) or not isinstance(request_count, int) or request_count < 0:
        raise ValueError("request_count must be a non-negative integer.")
    if isinstance(result_count, bool) or not isinstance(result_count, int) or result_count < 0:
        raise ValueError("result_count must be a non-negative integer.")
    attempt.status = status
    attempt.request_count = request_count
    attempt.result_count = result_count
    attempt.http_status = http_status
    attempt.error_code = error_code
    attempt.request_url = request_url
    attempt.metadata_json = dict(metadata_json or {})
    attempt.completed_at = datetime.now(UTC)
    await session.flush()
    return attempt


async def list_wikidata_attempts(
    session: AsyncSession, *, source_id: UUID, limit: int = 20
) -> list[WikidataFetchAttempt]:
    if not isinstance(source_id, UUID):
        raise ValueError("source_id must be a UUID.")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100.")
    result = await session.scalars(
        select(WikidataFetchAttempt)
        .where(WikidataFetchAttempt.source_id == source_id)
        .order_by(WikidataFetchAttempt.created_at.desc(), WikidataFetchAttempt.id.desc())
        .limit(limit)
    )
    return list(result.all())
