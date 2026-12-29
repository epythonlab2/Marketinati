"""Validated state transitions and restart recovery for research runs."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from backend.app.models import ResearchRun


class ResearchRunStatus(StrEnum):
    """Persisted states for a research execution."""

    QUEUED = "queued"
    RUNNING = "running"
    PARTIAL = "partial"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class InvalidResearchRunTransition(ValueError):
    """Raised when a requested research-run state transition is not allowed."""


_ACTIVE_STATUSES = {
    ResearchRunStatus.QUEUED,
    ResearchRunStatus.RUNNING,
    ResearchRunStatus.PARTIAL,
}

_ALLOWED_TRANSITIONS = {
    ResearchRunStatus.QUEUED: {
        ResearchRunStatus.RUNNING,
        ResearchRunStatus.CANCELLED,
        ResearchRunStatus.FAILED,
    },
    ResearchRunStatus.RUNNING: {
        ResearchRunStatus.PARTIAL,
        ResearchRunStatus.COMPLETED,
        ResearchRunStatus.FAILED,
        ResearchRunStatus.CANCELLED,
    },
    ResearchRunStatus.PARTIAL: {
        ResearchRunStatus.RUNNING,
        ResearchRunStatus.COMPLETED,
        ResearchRunStatus.FAILED,
        ResearchRunStatus.CANCELLED,
    },
    ResearchRunStatus.FAILED: {ResearchRunStatus.QUEUED},
    ResearchRunStatus.COMPLETED: set(),
    ResearchRunStatus.CANCELLED: set(),
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def transition_research_run(
    run: ResearchRun,
    target: ResearchRunStatus,
    *,
    now: datetime | None = None,
    stage: str | None = None,
    progress: dict[str, Any] | None = None,
    failure_reason: str | None = None,
) -> ResearchRun:
    """Validate and apply one state transition to a research run."""
    current = ResearchRunStatus(run.status)
    if target not in _ALLOWED_TRANSITIONS[current]:
        raise InvalidResearchRunTransition(
            f"Research run cannot transition from {current.value} to {target.value}."
        )

    timestamp = now or _utc_now()
    if target == ResearchRunStatus.RUNNING and current == ResearchRunStatus.QUEUED:
        run.started_at = timestamp
    if target in {
        ResearchRunStatus.COMPLETED,
        ResearchRunStatus.FAILED,
        ResearchRunStatus.CANCELLED,
    }:
        run.completed_at = timestamp
    if target == ResearchRunStatus.FAILED:
        if not failure_reason:
            raise ValueError("A failure reason is required when failing a research run.")
        run.failure_reason = failure_reason
        run.error_message = failure_reason
    elif failure_reason is not None:
        raise ValueError("A failure reason can only be set when transitioning to failed.")

    if stage is not None:
        run.stage = stage
    if progress is not None:
        run.progress = dict(progress)
    run.status = target.value
    return run


def request_run_cancellation(
    run: ResearchRun, *, now: datetime | None = None
) -> ResearchRun:
    """Cancel queued work immediately or persist a request for a running worker."""
    status = ResearchRunStatus(run.status)
    if status == ResearchRunStatus.QUEUED:
        return transition_research_run(run, ResearchRunStatus.CANCELLED, now=now)
    if status not in {ResearchRunStatus.RUNNING, ResearchRunStatus.PARTIAL}:
        raise InvalidResearchRunTransition(
            f"Cancellation cannot be requested for a {status.value} research run."
        )
    if run.cancel_requested_at is None:
        run.cancel_requested_at = now or _utc_now()
    return run


def retry_research_run(
    run: ResearchRun, *, now: datetime | None = None
) -> ResearchRun:
    """Requeue a failed run if its configured retry budget is not exhausted."""
    if ResearchRunStatus(run.status) != ResearchRunStatus.FAILED:
        raise InvalidResearchRunTransition("Only failed research runs can be retried.")
    if run.retry_count >= run.max_retries:
        raise InvalidResearchRunTransition("Research run retry limit has been reached.")

    timestamp = now or _utc_now()
    transition_research_run(run, ResearchRunStatus.QUEUED, now=timestamp)
    run.retry_count += 1
    run.last_retry_at = timestamp
    run.started_at = None
    run.completed_at = None
    run.failure_reason = None
    run.error_message = None
    run.cancel_requested_at = None
    run.recovery_metadata = {
        **(run.recovery_metadata or {}),
        "last_retry_at": timestamp.isoformat(),
        "retry_count": run.retry_count,
    }
    return run


def expire_timed_out_run(
    run: ResearchRun, *, now: datetime | None = None
) -> bool:
    """Fail an active run whose persisted deadline has elapsed."""
    timestamp = now or _utc_now()
    if ResearchRunStatus(run.status) not in _ACTIVE_STATUSES:
        return False
    if run.timeout_at is None or run.timeout_at > timestamp:
        return False
    run.status = ResearchRunStatus.FAILED.value
    run.completed_at = timestamp
    run.stage = "timed_out"
    run.failure_reason = "Research run exceeded its configured time limit."
    run.error_message = run.failure_reason
    return True


def recover_interrupted_run(
    run: ResearchRun, *, now: datetime | None = None
) -> ResearchRun:
    """Move a process-interrupted running run to a deterministic recoverable state."""
    if ResearchRunStatus(run.status) not in {
        ResearchRunStatus.RUNNING,
        ResearchRunStatus.PARTIAL,
    }:
        raise InvalidResearchRunTransition(
            "Only running or partial research runs can be recovered."
        )

    timestamp = now or _utc_now()
    metadata = dict(run.recovery_metadata or {})
    metadata["last_interrupted_at"] = timestamp.isoformat()
    metadata["recovery_count"] = int(metadata.get("recovery_count", 0)) + 1
    run.recovery_metadata = metadata

    if expire_timed_out_run(run, now=timestamp):
        return run
    if run.retry_count < run.max_retries:
        run.retry_count += 1
        run.last_retry_at = timestamp
        run.status = ResearchRunStatus.QUEUED.value
        run.started_at = None
        run.completed_at = None
        run.stage = "recovery_pending"
    else:
        run.status = ResearchRunStatus.FAILED.value
        run.completed_at = timestamp
        run.failure_reason = "Research run was interrupted and its retry limit is exhausted."
        run.error_message = run.failure_reason
    return run
