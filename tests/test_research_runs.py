"""Tests for research-run state transitions and recovery rules."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from backend.app.models import ResearchRun
from backend.app.research.run_lifecycle import (
    InvalidResearchRunTransition,
    ResearchRunStatus,
    expire_timed_out_run,
    recover_interrupted_run,
    request_run_cancellation,
    retry_research_run,
    transition_research_run,
)


def make_run(**overrides: object) -> ResearchRun:
    values: dict[str, object] = {
        "project_id": uuid4(),
        "run_number": 1,
        "status": ResearchRunStatus.QUEUED.value,
        "query": "Assess demand for reusable packaging",
        "stage": "queued",
        "progress": {"completed": 0, "total": 4},
        "retry_count": 0,
        "max_retries": 2,
        "recovery_metadata": {},
        "ai_settings": {},
        "reproducibility_snapshot": {"schema_version": 0, "status": "legacy_unknown"},
    }
    values.update(overrides)
    return ResearchRun(**values)


def test_run_transitions_record_start_and_completion_timestamps() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run()

    transition_research_run(run, ResearchRunStatus.RUNNING, now=now, stage="collecting")
    assert run.status == "running"
    assert run.started_at == now
    assert run.stage == "collecting"

    completed_at = now + timedelta(minutes=5)
    transition_research_run(
        run,
        ResearchRunStatus.COMPLETED,
        now=completed_at,
        stage="complete",
        progress={"completed": 4, "total": 4},
    )
    assert run.status == "completed"
    assert run.completed_at == completed_at
    assert run.progress == {"completed": 4, "total": 4}


def test_invalid_terminal_transition_is_rejected() -> None:
    run = make_run(status="completed")

    with pytest.raises(InvalidResearchRunTransition, match="cannot transition"):
        transition_research_run(run, ResearchRunStatus.RUNNING)


def test_failure_requires_a_reason_and_retry_budget_is_enforced() -> None:
    run = make_run(status="running", retry_count=0, max_retries=1)

    with pytest.raises(ValueError, match="failure reason is required"):
        transition_research_run(run, ResearchRunStatus.FAILED)

    transition_research_run(run, ResearchRunStatus.FAILED, failure_reason="Source request failed.")
    retry_research_run(run, now=datetime(2026, 12, 29, 7, 5, tzinfo=UTC))
    assert run.status == "queued"
    assert run.retry_count == 1
    assert run.failure_reason is None

    transition_research_run(
        run, ResearchRunStatus.RUNNING, now=datetime(2026, 12, 29, 7, 6, tzinfo=UTC)
    )
    transition_research_run(
        run,
        ResearchRunStatus.FAILED,
        now=datetime(2026, 12, 29, 7, 7, tzinfo=UTC),
        failure_reason="Model unavailable.",
    )
    with pytest.raises(InvalidResearchRunTransition, match="retry limit"):
        retry_research_run(run)


def test_cancellation_is_immediate_for_queued_runs_and_requested_for_running_runs() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    queued = make_run()
    request_run_cancellation(queued, now=now)
    assert queued.status == "cancelled"
    assert queued.completed_at == now

    running = make_run(status="running")
    request_run_cancellation(running, now=now)
    assert running.status == "running"
    assert running.cancel_requested_at == now


def test_restart_recovery_requeues_and_consumes_retry_budget() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run(status="running", retry_count=0, max_retries=1)
    recover_interrupted_run(run, now=now)

    assert run.status == "queued"
    assert run.retry_count == 1
    assert run.stage == "recovery_pending"
    assert run.recovery_metadata["recovery_count"] == 1

    run.status = "running"
    recover_interrupted_run(run, now=now + timedelta(minutes=1))
    assert run.status == "failed"
    assert "retry limit is exhausted" in run.failure_reason


def test_elapsed_timeout_fails_active_run_deterministically() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run(
        status="running",
        timeout_at=now - timedelta(seconds=1),
    )

    assert expire_timed_out_run(run, now=now) is True
    assert run.status == "failed"
    assert run.stage == "timed_out"
    assert run.completed_at == now

    assert expire_timed_out_run(run, now=now) is False


def test_recovery_does_not_requeue_a_run_past_its_deadline() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run(
        status="running",
        timeout_at=now - timedelta(seconds=1),
    )

    recover_interrupted_run(run, now=now)
    assert run.status == "failed"
    assert run.stage == "timed_out"


def test_partial_run_can_resume_and_complete() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run(status="running")
    transition_research_run(
        run,
        ResearchRunStatus.PARTIAL,
        now=now,
        stage="source_collection",
        progress={"completed": 2, "total": 4},
    )
    assert run.status == "partial"
    assert run.progress == {"completed": 2, "total": 4}

    transition_research_run(
        run,
        ResearchRunStatus.RUNNING,
        now=now + timedelta(minutes=1),
        stage="analysis",
    )
    transition_research_run(
        run,
        ResearchRunStatus.COMPLETED,
        now=now + timedelta(minutes=2),
    )
    assert run.status == "completed"


def test_restart_recovery_also_requeues_interrupted_partial_runs() -> None:
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)
    run = make_run(
        status="partial",
        retry_count=0,
        max_retries=1,
        progress={"completed": 2, "total": 4},
    )

    recover_interrupted_run(run, now=now)

    assert run.status == "queued"
    assert run.retry_count == 1
    assert run.progress == {"completed": 2, "total": 4}
    assert run.recovery_metadata["recovery_count"] == 1



def test_retry_preserves_original_reproducibility_snapshot() -> None:
    snapshot = {
        "schema_version": 1,
        "status": "captured",
        "workflow_version": "1",
        "query": "Original research question",
    }
    run = make_run(
        status="failed",
        retry_count=0,
        max_retries=1,
        reproducibility_snapshot=snapshot,
    )

    retry_research_run(run, now=datetime(2026, 12, 29, 7, 5, tzinfo=UTC))

    assert run.reproducibility_snapshot is snapshot
