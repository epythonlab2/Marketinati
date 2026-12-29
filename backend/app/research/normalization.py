"""Deterministic normalization contracts for source-backed research records.

Normalization is deliberately conservative: raw values and provenance are retained,
ambiguous values are reported, and fingerprints identify exact normalized content.
"""

from __future__ import annotations

import hashlib
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Any, Mapping
from urllib.parse import urlparse
from uuid import UUID


class IssueCode(StrEnum):
    """Machine-readable normalization and validation issue categories."""

    MISSING_CONTENT = "missing_content"
    INVALID_CONTENT = "invalid_content"
    INVALID_EVIDENCE_TYPE = "invalid_evidence_type"
    INVALID_SOURCE_METADATA = "invalid_source_metadata"
    MISSING_RESEARCH_RUN_ID = "missing_research_run_id"
    MISSING_SOURCE_ID = "missing_source_id"
    INVALID_SOURCE_URL = "invalid_source_url"
    MISSING_CAPTURED_AT = "missing_captured_at"
    INVALID_CAPTURED_AT = "invalid_captured_at"
    MISSING_EXTRACTION_METADATA = "missing_extraction_metadata"
    INVALID_EXTRACTION_METADATA = "invalid_extraction_metadata"
    AMBIGUOUS_PUBLISHED_AT = "ambiguous_published_at"
    INVALID_PUBLISHED_AT = "invalid_published_at"
    INVALID_GEOGRAPHY = "invalid_geography"


@dataclass(frozen=True, slots=True)
class NormalizationIssue:
    """A value that is missing, malformed, ambiguous, or unsupported."""

    code: IssueCode
    field: str
    message: str
    raw_value: Any = None


@dataclass(frozen=True, slots=True)
class RawSourceRecord:
    """Untrusted extracted content with the provenance supplied by its caller."""

    content: str | None
    research_run_id: UUID | None
    source_id: UUID | None
    canonical_url: str | None
    captured_at: datetime | str | None
    extraction_metadata: Mapping[str, Any] | None
    evidence_type: str = "observation"
    locator: str | None = None
    publisher: str | None = None
    published_at: str | datetime | date | None = None
    geography: Mapping[str, str] | None = None
    source_metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class NormalizedResearchRecord:
    """Normalized content plus unchanged raw values and source provenance."""

    raw_content: str | None
    normalized_content: str | None
    content_hash: str | None
    research_run_id: UUID | None
    source_id: UUID | None
    canonical_url: str | None
    publisher: str | None
    evidence_type: str
    locator: str | None
    raw_captured_at: datetime | str | None
    captured_at: datetime | None
    raw_published_at: str | datetime | date | None
    published_at: datetime | date | None
    geography: Mapping[str, str]
    extraction_metadata: Mapping[str, Any]
    source_metadata: Mapping[str, Any]
    issues: tuple[NormalizationIssue, ...]

    @property
    def is_valid(self) -> bool:
        """Return whether all required provenance and content checks passed."""

        blocking = {
            IssueCode.MISSING_CONTENT,
            IssueCode.INVALID_CONTENT,
            IssueCode.INVALID_EVIDENCE_TYPE,
            IssueCode.INVALID_SOURCE_METADATA,
            IssueCode.MISSING_RESEARCH_RUN_ID,
            IssueCode.MISSING_SOURCE_ID,
            IssueCode.INVALID_SOURCE_URL,
            IssueCode.MISSING_CAPTURED_AT,
            IssueCode.INVALID_CAPTURED_AT,
            IssueCode.MISSING_EXTRACTION_METADATA,
            IssueCode.INVALID_EXTRACTION_METADATA,
        }
        return not any(issue.code in blocking for issue in self.issues)

    @property
    def duplicate_key(self) -> tuple[UUID, UUID, str] | None:
        """Return the database-aligned exact-duplicate identity when available."""

        if (
            self.research_run_id is None
            or self.source_id is None
            or self.content_hash is None
        ):
            return None
        return self.research_run_id, self.source_id, self.content_hash


def _normalize_text(value: str) -> str:
    """Normalize Unicode and line endings without rewriting internal wording."""

    normalized = unicodedata.normalize("NFC", value)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    return normalized.strip()


def _parse_captured_at(
    value: datetime | str | None,
) -> tuple[datetime | None, IssueCode | None]:
    if value is None or value == "":
        return None, IssueCode.MISSING_CAPTURED_AT
    try:
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
    except ValueError:
        return None, IssueCode.INVALID_CAPTURED_AT
    if not isinstance(parsed, datetime) or parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, IssueCode.INVALID_CAPTURED_AT
    return parsed.astimezone(timezone.utc), None


def _parse_published_at(
    value: str | datetime | date | None,
) -> tuple[datetime | date | None, IssueCode | None]:
    """Parse only unambiguous ISO dates or timezone-aware ISO datetimes."""

    if value is None or value == "":
        return None, None
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            return None, IssueCode.AMBIGUOUS_PUBLISHED_AT
        return value.astimezone(timezone.utc), None
    if isinstance(value, date):
        return value, None
    try:
        return date.fromisoformat(value), None
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None, IssueCode.AMBIGUOUS_PUBLISHED_AT
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None, IssueCode.AMBIGUOUS_PUBLISHED_AT
    return parsed.astimezone(timezone.utc), None


def _normalize_geography(
    value: Mapping[str, str] | None,
) -> tuple[dict[str, str], bool]:
    if value is None:
        return {}, True
    normalized: dict[str, str] = {}
    for key, item in value.items():
        if not isinstance(key, str) or not key.strip() or not isinstance(item, str):
            return {}, False
        clean_key = key.strip()
        clean_value = item.strip()
        if not clean_value:
            return {}, False
        normalized[clean_key] = clean_value
    return normalized, True


def normalize_record(raw: RawSourceRecord) -> NormalizedResearchRecord:
    """Validate and normalize one raw record without inferring missing information.

    The content hash is SHA-256 over conservative normalized text. The full
    duplicate identity additionally includes the research-run and source UUIDs,
    so independently published sources can never be collapsed by this function.
    """

    issues: list[NormalizationIssue] = []

    if not isinstance(raw.content, str):
        normalized_content = None
        content_hash = None
        code = IssueCode.MISSING_CONTENT if raw.content is None else IssueCode.INVALID_CONTENT
        issues.append(
            NormalizationIssue(code, "content", "Source content must be a non-empty string.", raw.content)
        )
    elif not raw.content.strip():
        normalized_content = None
        content_hash = None
        issues.append(
            NormalizationIssue(
                IssueCode.MISSING_CONTENT,
                "content",
                "Source content is required and cannot be empty.",
                raw.content,
            )
        )
    else:
        normalized_content = _normalize_text(raw.content)
        content_hash = hashlib.sha256(normalized_content.encode("utf-8")).hexdigest()

    if raw.evidence_type not in {"quote", "statistic", "observation", "dataset_row", "other"}:
        issues.append(
            NormalizationIssue(
                IssueCode.INVALID_EVIDENCE_TYPE,
                "evidence_type",
                "Evidence type is not supported by the evidence model.",
                raw.evidence_type,
            )
        )

    if raw.research_run_id is None:
        issues.append(
            NormalizationIssue(
                IssueCode.MISSING_RESEARCH_RUN_ID,
                "research_run_id",
                "A research run reference is required.",
            )
        )
    if raw.source_id is None:
        issues.append(
            NormalizationIssue(
                IssueCode.MISSING_SOURCE_ID,
                "source_id",
                "A source reference is required.",
            )
        )

    canonical_url = raw.canonical_url.strip() if isinstance(raw.canonical_url, str) else ""
    parsed_url = urlparse(canonical_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        canonical_url = None
        issues.append(
            NormalizationIssue(
                IssueCode.INVALID_SOURCE_URL,
                "canonical_url",
                "A valid HTTP or HTTPS source URL is required.",
                raw.canonical_url,
            )
        )

    captured_at, captured_issue = _parse_captured_at(raw.captured_at)
    if captured_issue is not None:
        message = (
            "A timezone-aware retrieval timestamp is required."
            if captured_issue == IssueCode.MISSING_CAPTURED_AT
            else "Retrieval timestamp must be a valid timezone-aware datetime."
        )
        issues.append(
            NormalizationIssue(
                captured_issue, "captured_at", message, raw.captured_at
            )
        )

    if not isinstance(raw.extraction_metadata, Mapping) or not raw.extraction_metadata:
        code = (
            IssueCode.MISSING_EXTRACTION_METADATA
            if not raw.extraction_metadata
            else IssueCode.INVALID_EXTRACTION_METADATA
        )
        issues.append(
            NormalizationIssue(
                code,
                "extraction_metadata",
                "Non-empty extraction metadata is required.",
                raw.extraction_metadata,
            )
        )
        extraction_metadata: Mapping[str, Any] = {}
    elif not all(isinstance(key, str) and key.strip() for key in raw.extraction_metadata):
        extraction_metadata = {}
        issues.append(
            NormalizationIssue(
                IssueCode.INVALID_EXTRACTION_METADATA,
                "extraction_metadata",
                "Extraction metadata keys must be non-empty strings.",
                raw.extraction_metadata,
            )
        )
    else:
        extraction_metadata = dict(raw.extraction_metadata)

    published_at, published_issue = _parse_published_at(raw.published_at)
    if published_issue is not None:
        issues.append(
            NormalizationIssue(
                published_issue,
                "published_at",
                "Publication date is ambiguous or lacks timezone information; raw value retained.",
                raw.published_at,
            )
        )

    if not isinstance(raw.source_metadata, Mapping):
        issues.append(
            NormalizationIssue(
                IssueCode.INVALID_SOURCE_METADATA,
                "source_metadata",
                "Source metadata must be a mapping.",
                raw.source_metadata,
            )
        )

    geography, geography_valid = _normalize_geography(raw.geography)
    if not geography_valid:
        issues.append(
            NormalizationIssue(
                IssueCode.INVALID_GEOGRAPHY,
                "geography",
                "Geography must contain only non-empty string field names and values.",
                raw.geography,
            )
        )

    return NormalizedResearchRecord(
        raw_content=raw.content,
        normalized_content=normalized_content,
        content_hash=content_hash,
        research_run_id=raw.research_run_id,
        source_id=raw.source_id,
        canonical_url=canonical_url,
        publisher=raw.publisher,
        evidence_type=raw.evidence_type,
        locator=raw.locator,
        raw_captured_at=raw.captured_at,
        captured_at=captured_at,
        raw_published_at=raw.published_at,
        published_at=published_at,
        geography=geography,
        extraction_metadata=extraction_metadata,
        source_metadata=(
            dict(raw.source_metadata)
            if isinstance(raw.source_metadata, Mapping)
            else {}
        ),
        issues=tuple(issues),
    )
