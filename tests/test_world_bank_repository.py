"""Tests for source retrieval attempt persistence helpers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from backend.app.models import SourceFetchAttempt
from backend.app.research.world_bank_repository import (
    create_fetch_attempt,
    finish_fetch_attempt,
    list_fetch_attempts,
)


def test_create_attempt_flushes_without_committing():
    session = SimpleNamespace(add=lambda value: None, flush=AsyncMock())

    async def exercise():
        attempt = await create_fetch_attempt(
            session,
            source_id=uuid4(),
            research_run_id=uuid4(),
            country_code="ETH",
            indicator_code="SP.POP.TOTL",
            start_year=2000,
            end_year=2024,
        )
        assert isinstance(attempt, SourceFetchAttempt)
        assert attempt.status == "started"
        assert attempt.adapter_id == "world_bank_indicators_v2"
        session.flush.assert_awaited_once()

    asyncio.run(exercise())


def test_finish_attempt_records_terminal_outcome():
    session = SimpleNamespace(flush=AsyncMock())
    attempt = SourceFetchAttempt(
        source_id=uuid4(),
        research_run_id=uuid4(),
        adapter_id="world_bank_indicators_v2",
        country_code="ETH",
        indicator_code="SP.POP.TOTL",
        start_year=2000,
        end_year=2024,
        status="started",
        attempt_count=0,
        result_count=0,
        metadata_json={},
    )

    async def exercise():
        result = await finish_fetch_attempt(
            session,
            attempt,
            status="success",
            attempt_count=2,
            result_count=100,
            http_status=200,
            request_url="https://api.worldbank.org/v2/country/ETH/indicator/SP.POP.TOTL",
            metadata_json={"dataset_name": "World Development Indicators"},
        )
        assert result.status == "success"
        assert result.attempt_count == 2
        assert result.result_count == 100
        assert result.completed_at is not None
        session.flush.assert_awaited_once()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("status", "attempt_count", "result_count"),
    [
        ("unknown", 1, 0),
        ("success", -1, 0),
        ("success", 1, -1),
        ("success", True, 0),
    ],
)
def test_finish_attempt_rejects_invalid_values(status, attempt_count, result_count):
    session = SimpleNamespace(flush=AsyncMock())
    attempt = SimpleNamespace()

    async def exercise():
        with pytest.raises(ValueError):
            await finish_fetch_attempt(
                session,
                attempt,
                status=status,
                attempt_count=attempt_count,
                result_count=result_count,
            )
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_list_attempts_validates_scope_and_limit():
    session = SimpleNamespace(scalars=AsyncMock())

    async def exercise():
        with pytest.raises(ValueError, match="source_id must be a UUID"):
            await list_fetch_attempts(session, source_id="bad")
        with pytest.raises(ValueError, match="limit must be between"):
            await list_fetch_attempts(session, source_id=uuid4(), limit=101)
        session.scalars.assert_not_awaited()

    asyncio.run(exercise())
