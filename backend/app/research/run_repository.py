"""Database operations for durable research-run creation and recovery."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import ResearchRun
from backend.app.schemas.reproducibility import ReproducibilitySnapshot
from backend.app.research.run_lifecycle import (
    ResearchRunStatus,
    recover_interrupted_run,
)


async def create_or_get_active_research_run(
    session: AsyncSession,
    *,
    project_id: UUID,
    query: str,
    idempotency_key: str | None,
    geography: str | None = None,
    timeout_seconds: int = 1800,
    max_retries: int = 3,
    ai_provider: str | None = None,
    ai_model: str | None = None,
    ai_model_version: str | None = None,
    ai_settings: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> tuple[ResearchRun, bool]:
    """Create a run once per active project/idempotency key.

    A transaction-scoped PostgreSQL advisory lock serializes run-number allocation
    for a project. The partial unique index remains the final idempotency safeguard.
    The caller owns and commits the surrounding transaction.
    """
    if not query.strip():
        raise ValueError("Research query must not be empty.")
    if timeout_seconds <= 0:
        raise ValueError("timeout_seconds must be greater than zero.")
    if max_retries < 0:
        raise ValueError("max_retries must not be negative.")
    if idempotency_key is not None:
        idempotency_key = idempotency_key.strip()
        if not idempotency_key:
            raise ValueError("idempotency_key must be non-empty when provided.")
        if len(idempotency_key) > 128:
            raise ValueError("idempotency_key must not exceed 128 characters.")

    timestamp = now or datetime.now(UTC)
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(project_id)))))

    active_statuses = [
        ResearchRunStatus.QUEUED.value,
        ResearchRunStatus.RUNNING.value,
        ResearchRunStatus.PARTIAL.value,
    ]
    if idempotency_key is not None:
        existing = await session.scalar(
            select(ResearchRun).where(
                ResearchRun.project_id == project_id,
                ResearchRun.idempotency_key == idempotency_key,
                ResearchRun.status.in_(active_statuses),
            )
        )
        if existing is not None:
            return existing, False

    latest_number = await session.scalar(
        select(func.coalesce(func.max(ResearchRun.run_number), 0)).where(
            ResearchRun.project_id == project_id
        )
    )
    run = ResearchRun(
        project_id=project_id,
        run_number=int(latest_number or 0) + 1,
        status=ResearchRunStatus.QUEUED.value,
        query=query.strip(),
        geography=geography,
        idempotency_key=idempotency_key,
        stage="queued",
        progress={"completed": 0, "total": None},
        retry_count=0,
        max_retries=max_retries,
        timeout_at=timestamp + timedelta(seconds=timeout_seconds),
        ai_provider=ai_provider,
        ai_model=ai_model,
        ai_model_version=ai_model_version,
        ai_settings=dict(ai_settings or {}),
        recovery_metadata={},
        reproducibility_snapshot=ReproducibilitySnapshot(
            schema_version=1,
            status="captured",
            captured_at=timestamp,
            workflow_version="1",
            query=query.strip(),
            geography=geography,
            ai_provider=ai_provider,
            ai_model=ai_model,
            ai_model_version=ai_model_version,
            ai_settings=dict(ai_settings or {}),
        ).model_dump(mode="json"),
    )
    session.add(run)
    await session.flush()
    return run, True


async def recover_interrupted_research_runs(
    session: AsyncSession, *, now: datetime | None = None
) -> int:
    """Recover all runs left running by a previous process.

    The caller owns the transaction and must commit the changes.
    """
    timestamp = now or datetime.now(UTC)
    result = await session.scalars(
        select(ResearchRun)
        .where(
            ResearchRun.status.in_(
                [ResearchRunStatus.RUNNING.value, ResearchRunStatus.PARTIAL.value]
            )
        )
        .with_for_update(skip_locked=True)
    )
    runs = list(result.all())
    for run in runs:
        recover_interrupted_run(run, now=timestamp)
    return len(runs)


async def get_research_run(
    session: AsyncSession,
    run_id: UUID,
    *,
    for_update: bool = False,
) -> ResearchRun | None:
    """Return one research run by UUID, optionally locking its row."""
    statement = select(ResearchRun).where(ResearchRun.id == run_id)
    if for_update:
        statement = statement.with_for_update()
    return await session.scalar(statement)


async def get_active_research_run(
    session: AsyncSession,
    project_id: UUID,
) -> ResearchRun | None:
    """Return the most recently created active run for a project."""
    active_statuses = [
        ResearchRunStatus.QUEUED.value,
        ResearchRunStatus.RUNNING.value,
        ResearchRunStatus.PARTIAL.value,
    ]
    statement = (
        select(ResearchRun)
        .where(
            ResearchRun.project_id == project_id,
            ResearchRun.status.in_(active_statuses),
        )
        .order_by(ResearchRun.created_at.desc(), ResearchRun.id.desc())
        .limit(1)
    )
    return await session.scalar(statement)
