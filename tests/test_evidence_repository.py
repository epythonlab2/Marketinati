"""Tests for provenance-preserving normalized evidence persistence."""

import asyncio
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from sqlalchemy.dialects.postgresql import dialect

from backend.app.research.evidence_repository import (
    _build_metadata,
    persist_normalized_evidence,
)
from backend.app.research.normalization import RawSourceRecord, normalize_record


def make_record(**overrides):
    values = {
        "content": "  Original\r\nmarket evidence  ",
        "research_run_id": uuid4(),
        "source_id": uuid4(),
        "canonical_url": "https://example.com/report",
        "captured_at": datetime(2026, 12, 29, 9, 30, tzinfo=UTC),
        "extraction_metadata": {"method": "html", "version": 1},
        "evidence_type": "observation",
        "publisher": "Example Publisher",
        "published_at": "2026-12-20",
        "geography": {"country": "Ethiopia"},
        "source_metadata": {"license": "public"},
    }
    values.update(overrides)
    return normalize_record(RawSourceRecord(**values))


def test_metadata_preserves_raw_provenance_and_date_only_publication() -> None:
    record = make_record()

    metadata = _build_metadata(record)

    assert metadata["raw_content"] == "  Original\r\nmarket evidence  "
    assert metadata["canonical_url"] == "https://example.com/report"
    assert metadata["publisher"] == "Example Publisher"
    assert metadata["geography"] == {"country": "Ethiopia"}
    assert metadata["extraction_metadata"]["method"] == "html"
    assert metadata["source_metadata"]["license"] == "public"
    assert metadata["raw_published_at"] == "2026-12-20"
    assert metadata["published_date"] == "2026-12-20"


def test_date_only_publication_is_not_mapped_to_timestamp() -> None:
    record = make_record()
    assert isinstance(record.published_at, date)
    assert not isinstance(record.published_at, datetime)


def test_invalid_record_is_rejected_before_database_write() -> None:
    record = make_record(content="   ")
    session = Mock()

    async def exercise() -> None:
        with pytest.raises(ValueError, match="blocking issues"):
            await persist_normalized_evidence(session, record)

        session.execute.assert_not_called()

    asyncio.run(exercise())


def test_insert_persists_normalized_fields_and_returns_created_row() -> None:
    evidence = Mock()
    result = Mock()
    result.scalar_one_or_none.return_value = evidence
    session = Mock()
    session.execute = AsyncMock(return_value=result)
    session.scalar = AsyncMock()

    async def exercise() -> None:
        saved, created = await persist_normalized_evidence(session, make_record())

        assert saved is evidence
        assert created is True
        session.execute.assert_awaited_once()
        statement = session.execute.await_args.args[0]
        compiled = statement.compile(dialect=dialect())
        params = compiled.params
        assert params["content"] == "Original\nmarket evidence"
        assert len(params["content_hash"]) == 64
        assert params["published_at"] is None
        assert params["metadata_json"]["raw_content"] == "  Original\r\nmarket evidence  "
        session.scalar.assert_not_awaited()
        session.commit.assert_not_called()

    asyncio.run(exercise())


def test_duplicate_returns_existing_row_without_creating_another() -> None:
    existing = Mock()
    result = Mock()
    result.scalar_one_or_none.return_value = None
    session = Mock()
    session.execute = AsyncMock(return_value=result)
    session.scalar = AsyncMock(return_value=existing)
    record = make_record()

    async def exercise() -> None:
        saved, created = await persist_normalized_evidence(session, record)

        assert saved is existing
        assert created is False
        session.execute.assert_awaited_once()
        session.scalar.assert_awaited_once()
        session.commit.assert_not_called()

    asyncio.run(exercise())


def test_independent_sources_use_distinct_duplicate_keys() -> None:
    first = make_record()
    second = make_record(source_id=uuid4(), content=first.raw_content)

    assert first.content_hash == second.content_hash
    assert first.duplicate_key != second.duplicate_key


def test_timezone_aware_publication_datetime_maps_to_timestamp() -> None:
    record = make_record(published_at="2026-12-20T10:00:00+03:00")

    assert record.published_at == datetime(2026, 12, 20, 7, 0, tzinfo=UTC)


<<<<<<< HEAD
=======

>>>>>>> origin/main
def test_timezone_aware_publication_datetime_is_persisted_as_utc() -> None:
    result = Mock()
    result.scalar_one_or_none.return_value = Mock()
    session = Mock()
    session.execute = AsyncMock(return_value=result)
    session.scalar = AsyncMock()
    record = make_record(published_at="2026-12-20T10:00:00+03:00")

    async def exercise() -> None:
        await persist_normalized_evidence(session, record)

        statement = session.execute.await_args.args[0]
        params = statement.compile(dialect=dialect()).params
        assert params["published_at"] == datetime(2026, 12, 20, 7, 0, tzinfo=UTC)

    asyncio.run(exercise())


def test_unsupported_metadata_value_is_rejected_before_database_write() -> None:
    record = make_record(source_metadata={"unsupported": object()})
    session = Mock()

    async def exercise() -> None:
        with pytest.raises(ValueError, match="Unsupported value"):
            await persist_normalized_evidence(session, record)

        session.execute.assert_not_called()

    asyncio.run(exercise())
