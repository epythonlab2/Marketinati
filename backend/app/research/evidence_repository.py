"""Persistence helpers for normalized, provenance-backed evidence."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime
from math import isfinite
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Evidence
from backend.app.research.normalization import NormalizedResearchRecord


def _json_safe(value: Any) -> Any:
    """Convert supported provenance values to JSON-safe primitives."""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError("Evidence metadata cannot contain non-finite numbers.")
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("Evidence metadata mapping keys must be strings.")
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    raise ValueError(f"Unsupported value in evidence metadata: {type(value).__name__}.")


def _build_metadata(record: NormalizedResearchRecord) -> dict[str, Any]:
    """Build a JSON-safe metadata document without discarding raw provenance."""
    metadata = {
        "schema_version": 1,
        "raw_content": record.raw_content,
        "canonical_url": record.canonical_url,
        "publisher": record.publisher,
        "geography": record.geography,
        "extraction_metadata": record.extraction_metadata,
        "source_metadata": record.source_metadata,
        "raw_captured_at": record.raw_captured_at,
        "raw_published_at": record.raw_published_at,
        "published_date": (
<<<<<<< HEAD
            record.published_at
            if isinstance(record.published_at, date)
            and not isinstance(record.published_at, datetime)
            else None
=======
            record.published_at if isinstance(record.published_at, date)
            and not isinstance(record.published_at, datetime) else None
>>>>>>> origin/main
        ),
        "normalization_issues": [
            {
                "code": issue.code.value,
                "field": issue.field,
                "message": issue.message,
                "raw_value": issue.raw_value,
            }
            for issue in record.issues
        ],
    }
    safe_metadata = _json_safe(metadata)
    # Validate the final shape exactly as the JSON database column will receive it.
    json.dumps(safe_metadata, allow_nan=False)
    return safe_metadata


def _validate_record(record: NormalizedResearchRecord) -> None:
    """Reject incomplete or invalid records before issuing any database write."""
    if not record.is_valid:
        raise ValueError("Cannot persist a normalized record with blocking issues.")
    if not isinstance(record.research_run_id, UUID):
        raise ValueError("research_run_id must be a UUID.")
    if not isinstance(record.source_id, UUID):
        raise ValueError("source_id must be a UUID.")
    if not isinstance(record.normalized_content, str) or not record.normalized_content:
        raise ValueError("normalized_content must be a non-empty string.")
    if (
        not isinstance(record.content_hash, str)
        or len(record.content_hash) != 64
        or any(character not in "0123456789abcdef" for character in record.content_hash)
    ):
        raise ValueError("content_hash must be a lowercase SHA-256 hex digest.")
    expected_hash = hashlib.sha256(record.normalized_content.encode("utf-8")).hexdigest()
    if record.content_hash != expected_hash:
        raise ValueError("content_hash does not match normalized_content.")
    if not isinstance(record.captured_at, datetime):
        raise ValueError("captured_at must be a timezone-aware datetime.")
    if record.captured_at.tzinfo is None or record.captured_at.utcoffset() is None:
        raise ValueError("captured_at must be a timezone-aware datetime.")
    if not isinstance(record.canonical_url, str) or not record.canonical_url:
        raise ValueError("canonical_url is required.")
    parsed_url = urlparse(record.canonical_url)
    if parsed_url.scheme not in {"http", "https"} or not parsed_url.netloc:
        raise ValueError("canonical_url must be a valid HTTP or HTTPS URL.")
    if record.evidence_type not in {"quote", "statistic", "observation", "dataset_row", "other"}:
        raise ValueError("evidence_type is not supported by the evidence model.")
    if record.locator is not None and not isinstance(record.locator, str):
        raise ValueError("locator must be a string when provided.")
    if record.publisher is not None and not isinstance(record.publisher, str):
        raise ValueError("publisher must be a string when provided.")
    if not isinstance(record.extraction_metadata, Mapping) or not record.extraction_metadata:
        raise ValueError("extraction_metadata must be a non-empty mapping.")
    if not isinstance(record.source_metadata, Mapping):
        raise ValueError("source_metadata must be a mapping.")
    if not isinstance(record.geography, Mapping):
        raise ValueError("geography must be a mapping.")
    if record.published_at is not None and not isinstance(record.published_at, (date, datetime)):
        raise ValueError("published_at must be a date or datetime.")
    if isinstance(record.published_at, datetime) and (
        record.published_at.tzinfo is None or record.published_at.utcoffset() is None
    ):
        raise ValueError("published_at datetime must be timezone-aware.")


async def persist_normalized_evidence(
    session: AsyncSession,
    record: NormalizedResearchRecord,
) -> tuple[Evidence, bool]:
    """Persist evidence once, returning (row, created); the caller owns the transaction.

    PostgreSQL's named unique constraint arbitrates concurrent duplicate inserts.
    A conflicting insert does nothing, after which the existing row is selected.
    This function deliberately never commits or rolls back the caller's transaction.
    """
    _validate_record(record)
    metadata_json = _build_metadata(record)
<<<<<<< HEAD
    published_at = record.published_at if isinstance(record.published_at, datetime) else None
=======
    published_at = (
        record.published_at if isinstance(record.published_at, datetime) else None
    )
>>>>>>> origin/main
    values = {
        "research_run_id": record.research_run_id,
        "source_id": record.source_id,
        "evidence_type": record.evidence_type,
        "content": record.normalized_content,
        "content_hash": record.content_hash,
        "locator": record.locator,
        "captured_at": record.captured_at,
        "published_at": published_at,
        "metadata_json": metadata_json,
    }

    statement = (
        pg_insert(Evidence)
        .values(**values)
        .on_conflict_do_nothing(constraint="uq_evidence_run_source_hash")
        .returning(Evidence)
    )
    result = await session.execute(statement)
    created = result.scalar_one_or_none()
    if created is not None:
        return created, True

    existing = await session.scalar(
        select(Evidence).where(
            Evidence.research_run_id == record.research_run_id,
            Evidence.source_id == record.source_id,
            Evidence.content_hash == record.content_hash,
        )
    )
    if existing is None:
        raise RuntimeError("Evidence insert conflicted but the existing row was not found.")
    return existing, False
