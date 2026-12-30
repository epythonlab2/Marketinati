"""Tests for finding persistence helpers."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from backend.app.models import Evidence, Finding
from backend.app.research.finding_repository import (
    create_finding,
    get_finding,
    list_findings,
)


def test_create_finding_links_same_run_evidence_and_leaves_transaction_open() -> None:
    run_id, evidence_id = uuid4(), uuid4()
    evidence = Evidence()
    scalars = Mock()
    scalars.all.return_value = [evidence]
    session = SimpleNamespace(
        add=Mock(),
        flush=AsyncMock(),
        scalars=AsyncMock(return_value=scalars),
        commit=Mock(),
        rollback=Mock(),
    )

    async def exercise() -> None:
        finding = await create_finding(
            session,
            research_run_id=run_id,
            title="  Customer need  ",
            claim="  Customers need lower-cost delivery.  ",
            classification="hypothesis",
            confidence="medium",
            support_status="partial",
            evidence_ids=[evidence_id],
            metadata_json={"source": "interview"},
        )
        assert isinstance(finding, Finding)
        assert finding.title == "Customer need"
        assert finding.claim == "Customers need lower-cost delivery."
        assert finding.evidence_items == [evidence]
        session.add.assert_called_once_with(finding)
        session.flush.assert_awaited_once()
        session.commit.assert_not_called()
        session.rollback.assert_not_called()

    asyncio.run(exercise())


def test_create_finding_rejects_evidence_from_another_run_before_write() -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock(), scalars=AsyncMock())
    result = Mock()
    result.all.return_value = []
    session.scalars.return_value = result

    async def exercise() -> None:
        with pytest.raises(ValueError, match="same research run"):
            await create_finding(
                session,
                research_run_id=uuid4(),
                title="Claim",
                claim="A claim",
                classification="fact",
                evidence_ids=[uuid4()],
            )
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"research_run_id": "bad"}, "research_run_id must be a UUID"),
        ({"title": " "}, "title must be a non-empty string"),
        ({"title": "x" * 241}, "title must be a non-empty string"),
        ({"claim": " "}, "claim must be a non-empty string"),
        ({"classification": "opinion"}, "classification is not supported"),
        ({"confidence": "certain"}, "confidence must be"),
        ({"support_status": "verified"}, "support_status is not supported"),
        ({"metadata_json": []}, "metadata_json must be a mapping"),
        ({"evidence_ids": ["bad"]}, "Every evidence_id must be a UUID"),
        ({"metadata_json": {"score": float("nan")}}, "non-finite"),
    ],
)
def test_create_finding_rejects_invalid_values(overrides: dict[str, object], message: str) -> None:
    session = SimpleNamespace(add=Mock(), flush=AsyncMock(), scalars=AsyncMock())
    options: dict[str, object] = {
        "research_run_id": uuid4(),
        "title": "Finding",
        "claim": "A research claim",
        "classification": "fact",
    }
    options.update(overrides)

    async def exercise() -> None:
        with pytest.raises(ValueError, match=message):
            await create_finding(session, **options)
        session.add.assert_not_called()
        session.flush.assert_not_awaited()

    asyncio.run(exercise())


def test_get_finding_validates_id_and_returns_result() -> None:
    finding = Mock(spec=Finding)
    session = SimpleNamespace(get=AsyncMock(return_value=finding))

    async def exercise() -> None:
        finding_id = uuid4()
        assert await get_finding(session, finding_id) is finding
        session.get.assert_awaited_once_with(Finding, finding_id)

    asyncio.run(exercise())


def test_list_findings_filters_orders_and_paginates() -> None:
    scalars = Mock()
    scalars.all.return_value = []
    session = SimpleNamespace(scalars=AsyncMock(return_value=scalars))

    async def exercise() -> None:
        await list_findings(
            session,
            research_run_id=uuid4(),
            classification="fact",
            support_status="supported",
            limit=5,
            offset=10,
        )
        sql = str(session.scalars.await_args.args[0])
        assert "findings.research_run_id =" in sql
        assert "findings.classification =" in sql
        assert "findings.support_status =" in sql
        assert "ORDER BY findings.created_at DESC, findings.id DESC" in sql
        assert "LIMIT" in sql and "OFFSET" in sql

    asyncio.run(exercise())
