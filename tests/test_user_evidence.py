"""Focused tests for safe user-provided evidence import contracts."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import asyncio

import pytest

from backend.app.main import app
from backend.app.research.user_evidence import (
    MAX_CSV_BYTES,
    UserEvidenceValidationError,
    create_user_note,
    import_user_csv,
    parse_csv_evidence,
)


def test_csv_parser_preserves_rows_and_treats_formula_as_text():
    filename, rows = parse_csv_evidence(
        b"title,content,context\nObservation,=1+1,Interview note\n",
        "field-notes.csv",
    )
    assert filename == "field-notes.csv"
    assert rows == [{
        "title": "Observation",
        "content": "=1+1",
        "context": "Interview note",
        "reference_url": None,
    }]


@pytest.mark.parametrize(
    ("payload", "filename", "message"),
    [
        (b"content\\n", "empty.csv", "at least one data row"),
        (b"title\\nOnly title\\n", "missing.csv", "content column"),
        (b"content,extra\\nvalue,one,two\\n", "malformed.csv", "more values"),
        (b"content\\nvalue\\n", "notes.txt", ".csv"),
        (b"content\\n\\xff\\n", "encoding.csv", "UTF-8"),
    ],
)
def test_csv_parser_rejects_invalid_input(payload, filename, message):
    with pytest.raises(UserEvidenceValidationError, match=message):
        parse_csv_evidence(payload, filename)


def test_csv_parser_rejects_oversized_payload():
    with pytest.raises(UserEvidenceValidationError, match="must not exceed"):
        parse_csv_evidence(b"x" * (MAX_CSV_BYTES + 1), "large.csv")


def test_csv_parser_rejects_unknown_columns():
    with pytest.raises(UserEvidenceValidationError, match="Unsupported CSV columns"):
        parse_csv_evidence(b"content,secret\nvalue,other\n", "unknown.csv")


def test_csv_parser_rejects_invalid_reference_url():
    with pytest.raises(UserEvidenceValidationError, match="valid HTTP or HTTPS"):
        parse_csv_evidence(
            b"content,reference_url\nvalue,file:///etc/passwd\n", "reference.csv"
        )



def test_user_evidence_routes_are_documented():
    paths = app.openapi()["paths"]
    assert "/api/v1/projects/{project_id}/research-runs/{run_id}/evidence/notes" in paths
    assert "/api/v1/projects/{project_id}/research-runs/{run_id}/evidence/csv" in paths
    assert "/api/v1/research-runs/{run_id}/evidence" in paths



def test_note_import_persists_explicit_user_provenance():
    async def run():
        session = SimpleNamespace(
            get=AsyncMock(return_value=object()),
            scalar=AsyncMock(return_value=object()),
            add=Mock(),
            add_all=Mock(),
            flush=AsyncMock(),
        )
        records = await create_user_note(
            session,
            project_id=uuid4(),
            research_run_id=uuid4(),
            title="Customer interview",
            content="Several customers requested reusable packaging.",
            context="Interview notes",
            reference_url="https://example.com/reference",
        )
        source = session.add.call_args.args[0]
        evidence = records[0]
        assert source.source_origin == "user_provided"
        assert source.canonical_url is None
        assert source.metadata_json["independently_verified"] is False
        assert evidence.metadata_json["origin"] == "user_provided"
        assert evidence.metadata_json["supplied_context"] == "Interview notes"
        assert evidence.metadata_json["user_reference_url"] == "https://example.com/reference"
        assert evidence.published_at is None
        session.add_all.assert_called_once()

    asyncio.run(run())


def test_csv_import_keeps_identical_rows_as_distinct_evidence():
    async def run():
        session = SimpleNamespace(
            get=AsyncMock(return_value=object()),
            scalar=AsyncMock(return_value=object()),
            add=Mock(),
            add_all=Mock(),
            flush=AsyncMock(),
        )
        records = await import_user_csv(
            session,
            project_id=uuid4(),
            research_run_id=uuid4(),
            filename="interviews.csv",
            payload=b"content\\nSame customer observation\\nSame customer observation\\n",
        )
        assert len(records) == 2
        assert records[0].content_hash != records[1].content_hash
        assert records[0].metadata_json["row_number"] == 1
        assert records[1].metadata_json["row_number"] == 2
        assert records[0].metadata_json["original_filename"] == "interviews.csv"

    asyncio.run(run())


def test_invalid_csv_is_rejected_before_database_writes():
    async def run():
        session = SimpleNamespace(
            get=AsyncMock(),
            scalar=AsyncMock(),
            add=Mock(),
            add_all=Mock(),
            flush=AsyncMock(),
        )
        with pytest.raises(UserEvidenceValidationError, match="content column"):
            await import_user_csv(
                session,
                project_id=uuid4(),
                research_run_id=uuid4(),
                filename="invalid.csv",
                payload=b"title\\nNo content column\\n",
            )
        session.get.assert_not_awaited()
        session.add.assert_not_called()
        session.add_all.assert_not_called()

    asyncio.run(run())
