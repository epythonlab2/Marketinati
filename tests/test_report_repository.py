"""Tests for report persistence helpers."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.models import Report
from backend.app.research.report_repository import create_report, get_report, list_reports


def test_create_report_flushes_structured_content_without_committing() -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock(), commit=Mock(), rollback=Mock())
    generated_at = datetime(2026, 12, 30, 8, 0, tzinfo=UTC)

    async def exercise() -> None:
        report = await create_report(
            session,
            research_run_id=uuid4(),
            title="  Market overview  ",
            status="ready",
            format="json",
            content={"summary": "Evidence-led", "findings": [{"claim": "Demand exists"}]},
            generated_at=generated_at,
        )
        assert isinstance(report, Report)
        assert report.title == "Market overview"
        assert report.content["findings"][0]["claim"] == "Demand exists"
        assert report.generated_at == generated_at
        session.add.assert_called_once_with(report)
        session.flush.assert_awaited_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"research_run_id": "bad"}, "research_run_id must be a UUID"),
        ({"title": " "}, "title must be a non-empty string"),
        ({"title": "x" * 241}, "title must be a non-empty string"),
        ({"status": "published"}, "status is not supported"),
        ({"format": "pdf"}, "format must be json or markdown"),
        ({"content": []}, "content must be a mapping"),
        ({"content": {"ratio": float("nan")}}, "non-finite"),
        ({"generated_at": datetime(2026, 12, 30)}, "timezone-aware"),
    ],
)
def test_create_report_rejects_invalid_values(overrides: dict[str, object], message: str) -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock())
    options: dict[str, object] = {"research_run_id": uuid4(), "title": "Report"}
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_report(session, **options)
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_get_report_validates_id_and_list_reports_filters_and_orders() -> None:
    report = Mock(spec=Report)
    scalars = Mock()
    scalars.all.return_value = [report]
    session = SimpleNamespace(
        get=AsyncMock(return_value=report), scalars=AsyncMock(return_value=scalars)
    )
    report_id, run_id = uuid4(), uuid4()

    async def exercise() -> None:
        assert await get_report(session, report_id) is report
        assert await list_reports(
            session,
            research_run_id=run_id,
            status="ready",
            format="json",
            limit=5,
            offset=10,
        ) == [report]
        sql = str(session.scalars.await_args.args[0])
        assert "reports.research_run_id =" in sql
        assert "reports.status =" in sql
        assert "reports.format =" in sql
        assert "ORDER BY reports.created_at DESC, reports.id DESC" in sql
        assert "LIMIT" in sql and "OFFSET" in sql

    asyncio.run(exercise())
