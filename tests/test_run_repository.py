"""Tests for idempotent research-run persistence helpers."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.research.run_repository import create_or_get_active_research_run


def test_create_research_run_allocates_metadata_and_run_number() -> None:
    session = SimpleNamespace(
        execute=AsyncMock(),
        scalar=AsyncMock(side_effect=[None, 4]),
        add=Mock(),
        flush=AsyncMock(),
    )
    project_id = uuid4()
    now = datetime(2026, 12, 29, 7, 0, tzinfo=UTC)

    async def exercise() -> None:
        run, created = await create_or_get_active_research_run(
            session,
            project_id=project_id,
            query="  Assess local demand  ",
            idempotency_key=" request-123 ",
            timeout_seconds=600,
            max_retries=2,
            ai_provider="ollama",
            ai_model="local-model",
            now=now,
        )

        assert created is True
        assert run.project_id == project_id
        assert run.run_number == 5
        assert run.query == "Assess local demand"
        assert run.idempotency_key == "request-123"
        assert run.timeout_at == datetime(2026, 12, 29, 7, 10, tzinfo=UTC)
        assert run.retry_count == 0
        assert run.max_retries == 2
        assert run.ai_provider == "ollama"
        snapshot = run.reproducibility_snapshot
        assert snapshot["schema_version"] == 1
        assert snapshot["status"] == "captured"
        assert datetime.fromisoformat(snapshot["captured_at"].replace("Z", "+00:00")) == now
        assert snapshot["workflow_version"] == "1"
        assert snapshot["query"] == "Assess local demand"
        assert snapshot["ai_provider"] == "ollama"
        session.add.assert_called_once_with(run)
        session.flush.assert_awaited_once()

    asyncio.run(exercise())


def test_existing_active_idempotency_key_returns_same_run() -> None:
    original_snapshot = {"schema_version": 1, "status": "captured", "workflow_version": "1"}
    existing = SimpleNamespace(
        id=uuid4(), status="running", reproducibility_snapshot=original_snapshot
    )
    session = SimpleNamespace(
        execute=AsyncMock(),
        scalar=AsyncMock(return_value=existing),
        add=Mock(),
        flush=AsyncMock(),
    )

    async def exercise() -> None:
        run, created = await create_or_get_active_research_run(
            session,
            project_id=uuid4(),
            query="Assess local demand",
            idempotency_key="request-123",
        )

        assert run is existing
        assert created is False
        assert run.reproducibility_snapshot is original_snapshot
        session.add.assert_not_called()
        session.flush.assert_not_awaited()
        session.scalar.assert_awaited_once()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"query": "   "}, "query must not be empty"),
        ({"timeout_seconds": 0}, "timeout_seconds must be greater than zero"),
        ({"max_retries": -1}, "max_retries must not be negative"),
        ({"idempotency_key": "   "}, "idempotency_key must be non-empty"),
        ({"idempotency_key": "x" * 129}, "idempotency_key must not exceed 128"),
    ],
)
def test_create_research_run_rejects_invalid_options(
    overrides: dict[str, object], message: str
) -> None:
    session = SimpleNamespace(
        execute=AsyncMock(),
        scalar=AsyncMock(),
        add=Mock(),
        flush=AsyncMock(),
    )
    options: dict[str, object] = {
        "project_id": uuid4(),
        "query": "Assess local demand",
        "idempotency_key": "request-123",
    }
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_or_get_active_research_run(session, **options)

    asyncio.run(exercise())
