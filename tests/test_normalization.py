"""Tests for deterministic, provenance-preserving research normalization."""

from datetime import UTC, date, datetime
from uuid import uuid4

from backend.app.research.normalization import (
    IssueCode,
    RawSourceRecord,
    normalize_record,
)


def make_record(**overrides: object) -> RawSourceRecord:
    values: dict[str, object] = {
        "content": "  Market demand\r\n\r\n increased.  ",
        "research_run_id": uuid4(),
        "source_id": uuid4(),
        "canonical_url": "https://example.com/research",
        "captured_at": datetime(2026, 12, 29, 9, 0, tzinfo=UTC),
        "extraction_metadata": {"method": "html_text", "version": "1"},
        "publisher": "Example Research",
        "published_at": "2026-12-20",
        "geography": {"country": "Ethiopia", "city": "Addis Ababa"},
    }
    values.update(overrides)
    return RawSourceRecord(**values)  # type: ignore[arg-type]


def test_normalization_preserves_raw_content_and_normalizes_conservatively() -> None:
    raw = make_record()

    normalized = normalize_record(raw)

    assert normalized.is_valid
    assert normalized.raw_content == raw.content
    assert normalized.normalized_content == "Market demand\n\nincreased."
    assert normalized.content_hash is not None
    assert len(normalized.content_hash) == 64
    assert normalized.captured_at == raw.captured_at
    assert normalized.published_at == date(2026, 12, 20)
    assert normalized.geography == {"country": "Ethiopia", "city": "Addis Ababa"}


def test_normalization_is_deterministic_and_idempotent() -> None:
    raw = make_record()

    first = normalize_record(raw)
    second = normalize_record(raw)

    assert first == second
    assert first.content_hash == second.content_hash
    assert first.duplicate_key == second.duplicate_key


def test_ambiguous_publication_date_is_preserved_and_flagged() -> None:
    raw = make_record(published_at="03/04/2026")

    normalized = normalize_record(raw)

    assert normalized.raw_published_at == "03/04/2026"
    assert normalized.published_at is None
    assert any(issue.code == IssueCode.AMBIGUOUS_PUBLISHED_AT for issue in normalized.issues)
    assert normalized.is_valid


def test_timezone_naive_retrieval_timestamp_is_invalid() -> None:
    normalized = normalize_record(
        make_record(captured_at=datetime(2026, 12, 29, 9, 0))
    )

    assert not normalized.is_valid
    assert any(issue.code == IssueCode.INVALID_CAPTURED_AT for issue in normalized.issues)


def test_timezone_aware_publication_datetime_is_normalized_to_utc() -> None:
    published_at = datetime.fromisoformat("2026-12-20T12:00:00+03:00")

    normalized = normalize_record(make_record(published_at=published_at))

    assert normalized.published_at == datetime(2026, 12, 20, 9, 0, tzinfo=UTC)


def test_missing_required_provenance_is_reported_without_losing_content() -> None:
    normalized = normalize_record(
        make_record(
            research_run_id=None,
            source_id=None,
            canonical_url=None,
            captured_at=None,
            extraction_metadata=None,
        )
    )

    codes = {issue.code for issue in normalized.issues}
    assert not normalized.is_valid
    assert normalized.raw_content == "  Market demand\r\n\r\n increased.  "
    assert IssueCode.MISSING_RESEARCH_RUN_ID in codes
    assert IssueCode.MISSING_SOURCE_ID in codes
    assert IssueCode.INVALID_SOURCE_URL in codes
    assert IssueCode.MISSING_CAPTURED_AT in codes
    assert IssueCode.MISSING_EXTRACTION_METADATA in codes


def test_invalid_geography_is_flagged_without_inference() -> None:
    normalized = normalize_record(make_record(geography={"country": ""}))

    assert normalized.geography == {}
    assert any(issue.code == IssueCode.INVALID_GEOGRAPHY for issue in normalized.issues)


def test_same_content_from_independent_sources_has_distinct_duplicate_keys() -> None:
    run_id = uuid4()
    first_source_id = uuid4()
    second_source_id = uuid4()
    first = normalize_record(
        make_record(research_run_id=run_id, source_id=first_source_id)
    )
    second = normalize_record(
        make_record(research_run_id=run_id, source_id=second_source_id)
    )

    assert first.content_hash == second.content_hash
    assert first.duplicate_key != second.duplicate_key


def test_exact_duplicate_from_same_source_and_run_has_same_key() -> None:
    run_id = uuid4()
    source_id = uuid4()
    first = normalize_record(make_record(research_run_id=run_id, source_id=source_id))
    second = normalize_record(make_record(research_run_id=run_id, source_id=source_id))

    assert first.duplicate_key == second.duplicate_key


def test_invalid_source_url_is_flagged() -> None:
    normalized = normalize_record(make_record(canonical_url="file:///tmp/report.html"))

    assert not normalized.is_valid
    assert normalized.canonical_url is None
    assert any(issue.code == IssueCode.INVALID_SOURCE_URL for issue in normalized.issues)



def test_non_string_content_is_reported_as_invalid() -> None:
    normalized = normalize_record(make_record(content=123))

    assert not normalized.is_valid
    assert normalized.raw_content == 123
    assert any(issue.code == IssueCode.INVALID_CONTENT for issue in normalized.issues)


def test_malformed_source_metadata_is_reported() -> None:
    normalized = normalize_record(make_record(source_metadata=None))

    assert not normalized.is_valid
    assert normalized.source_metadata == {}
    assert any(issue.code == IssueCode.INVALID_SOURCE_METADATA for issue in normalized.issues)


def test_unsupported_evidence_type_is_reported() -> None:
    normalized = normalize_record(make_record(evidence_type="transcript"))

    assert not normalized.is_valid
    assert any(issue.code == IssueCode.INVALID_EVIDENCE_TYPE for issue in normalized.issues)
