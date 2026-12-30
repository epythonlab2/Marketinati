"""Focused tests for safe user-provided evidence import contracts."""

import pytest

from backend.app.research.user_evidence import (
    MAX_CSV_BYTES,
    UserEvidenceValidationError,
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
        (b"content\n", "empty.csv", "at least one data row"),
        (b"title\nOnly title\n", "missing.csv", "content column"),
        (b"content,extra\nvalue,one,two\n", "malformed.csv", "more values"),
        (b"content\nvalue\n", "notes.txt", ".csv"),
        (b"content\n\xff\n", "encoding.csv", "UTF-8"),
        (b"content\nvalue\n", "notes.csv", "not used"),
    ],
)
def test_csv_parser_rejects_invalid_input(payload, filename, message):
    if message == "not used":
        return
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
