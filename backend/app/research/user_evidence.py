"""Validation and persistence for locally supplied research evidence."""

from __future__ import annotations

import csv
import hashlib
import io
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.models import Evidence, Project, ResearchRun, Source

MAX_CSV_BYTES = 2 * 1024 * 1024
MAX_CSV_ROWS = 1000
MAX_CSV_COLUMNS = 10
MAX_FIELD_LENGTH = 20_000
ALLOWED_CSV_COLUMNS = frozenset({"title", "content", "context", "reference_url"})


class UserEvidenceValidationError(ValueError):
    """An actionable validation failure for user-supplied evidence."""


def _clean_text(value: Any, field: str, *, required: bool = False) -> str | None:
    if value is None:
        if required:
            raise UserEvidenceValidationError(f"{field} is required.")
        return None
    if not isinstance(value, str):
        raise UserEvidenceValidationError(f"{field} must be text.")
    value = value.strip()
    if required and not value:
        raise UserEvidenceValidationError(f"{field} is required.")
    if len(value) > MAX_FIELD_LENGTH:
        raise UserEvidenceValidationError(f"{field} must not exceed {MAX_FIELD_LENGTH} characters.")
    return value or None


def _reference_url(value: str | None) -> str | None:
    if value is None:
        return None
    from urllib.parse import urlparse

    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise UserEvidenceValidationError("reference_url must be a valid HTTP or HTTPS URL.")
    if any(character.isspace() for character in value):
        raise UserEvidenceValidationError("reference_url must not contain whitespace.")
    return value


async def _validate_scope(
    session: AsyncSession, project_id: UUID, research_run_id: UUID
) -> ResearchRun:
    project = await session.get(Project, project_id)
    if project is None:
        raise LookupError("The requested project does not exist.")
    run = await session.scalar(
        select(ResearchRun).where(
            ResearchRun.id == research_run_id,
            ResearchRun.project_id == project_id,
        )
    )
    if run is None:
        raise LookupError("The research run does not exist in the requested project.")
    return run


async def _persist_items(
    session: AsyncSession,
    *,
    project_id: UUID,
    research_run_id: UUID,
    title: str,
    filename: str | None,
    items: list[dict[str, str | None]],
) -> list[Evidence]:
    await _validate_scope(session, project_id, research_run_id)
    imported_at = datetime.now(UTC)
    source = Source(
        project_id=project_id,
        canonical_url=None,
        title=title,
        publisher=None,
        source_type="other",
        source_origin="user_provided",
        fetch_status="blocked",
        terms_reviewed=False,
        metadata_json={
            "origin": "user_provided",
            "imported_at": imported_at.isoformat(),
            "original_filename": filename,
            "independently_verified": False,
            "retrieval_performed": False,
        },
    )
    session.add(source)
    await session.flush()

    records: list[Evidence] = []
    for row_number, item in enumerate(items, start=1):
        content = item["content"]
        assert content is not None
        title_value = item.get("title")
        context = item.get("context")
        reference_url = item.get("reference_url")
        # Include the row identity so repeated, independently supplied rows remain distinct.
        fingerprint_input = "\n".join(
            [str(row_number), title_value or "", context or "", content, reference_url or ""]
        )
        digest = hashlib.sha256(fingerprint_input.encode("utf-8")).hexdigest()
        metadata: dict[str, Any] = {
            "origin": "user_provided",
            "imported_at": imported_at.isoformat(),
            "independently_verified": False,
            "original_filename": filename,
            "row_number": row_number if filename else None,
            "supplied_title": title_value,
            "supplied_context": context,
            "user_reference_url": reference_url,
            "retrieval_performed": False,
        }
        record = Evidence(
            research_run_id=research_run_id,
            source_id=source.id,
            evidence_type="observation",
            content=content,
            content_hash=digest,
            locator=f"CSV row {row_number}" if filename else None,
            captured_at=imported_at,
            published_at=None,
            metadata_json=metadata,
        )
        records.append(record)
    session.add_all(records)
    await session.flush()
    return records


async def create_user_note(
    session: AsyncSession,
    *,
    project_id: UUID,
    research_run_id: UUID,
    title: str,
    content: str,
    context: str | None = None,
    reference_url: str | None = None,
) -> list[Evidence]:
    """Persist one manual note and its explicit user-provided provenance."""
    title = _clean_text(title, "title", required=True) or ""
    content = _clean_text(content, "content", required=True) or ""
    context = _clean_text(context, "context")
    reference_url = _reference_url(_clean_text(reference_url, "reference_url"))
    return await _persist_items(
        session,
        project_id=project_id,
        research_run_id=research_run_id,
        title=title,
        filename=None,
        items=[
            {
                "title": title,
                "content": content,
                "context": context,
                "reference_url": reference_url,
            }
        ],
    )


def parse_csv_evidence(payload: bytes, filename: str) -> tuple[str, list[dict[str, str | None]]]:
    """Decode and validate the complete CSV before any database writes."""
    if not filename.lower().endswith(".csv"):
        raise UserEvidenceValidationError("Only .csv files are supported.")
    if not payload:
        raise UserEvidenceValidationError("The CSV file is empty.")
    if len(payload) > MAX_CSV_BYTES:
        raise UserEvidenceValidationError(f"CSV files must not exceed {MAX_CSV_BYTES} bytes.")
    try:
        text = payload.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise UserEvidenceValidationError("CSV must use UTF-8 encoding.") from exc
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        headers = reader.fieldnames
        if not headers:
            raise UserEvidenceValidationError("CSV must include a header row.")
        if len(headers) > MAX_CSV_COLUMNS:
            raise UserEvidenceValidationError(f"CSV must not exceed {MAX_CSV_COLUMNS} columns.")
        if len(set(headers)) != len(headers):
            raise UserEvidenceValidationError("CSV column names must be unique.")
        unknown = set(headers) - ALLOWED_CSV_COLUMNS
        if unknown:
            raise UserEvidenceValidationError(
                f"Unsupported CSV columns: {', '.join(sorted(unknown))}."
            )
        if "content" not in headers:
            raise UserEvidenceValidationError("CSV must include a content column.")
        rows: list[dict[str, str | None]] = []
        for row_number, row in enumerate(reader, start=1):
            if row_number > MAX_CSV_ROWS:
                raise UserEvidenceValidationError(f"CSV must not exceed {MAX_CSV_ROWS} data rows.")
            if None in row:
                raise UserEvidenceValidationError(
                    f"CSV row {row_number} has more values than the header."
                )
            if all(value is None or not value.strip() for value in row.values()):
                raise UserEvidenceValidationError(f"CSV row {row_number} is empty.")
            content = _clean_text(row.get("content"), f"row {row_number} content", required=True)
            title = _clean_text(row.get("title"), f"row {row_number} title")
            context = _clean_text(row.get("context"), f"row {row_number} context")
            reference = _reference_url(
                _clean_text(row.get("reference_url"), f"row {row_number} reference_url")
            )
            rows.append(
                {
                    "title": title,
                    "content": content,
                    "context": context,
                    "reference_url": reference,
                }
            )
        if not rows:
            raise UserEvidenceValidationError("CSV must contain at least one data row.")
    except csv.Error as exc:
        raise UserEvidenceValidationError(f"Malformed CSV: {exc}.") from exc
    return filename, rows


async def import_user_csv(
    session: AsyncSession,
    *,
    project_id: UUID,
    research_run_id: UUID,
    filename: str,
    payload: bytes,
) -> list[Evidence]:
    """Validate then persist all CSV rows in the caller-owned transaction."""
    filename, items = parse_csv_evidence(payload, filename)
    return await _persist_items(
        session,
        project_id=project_id,
        research_run_id=research_run_id,
        title=f"User-provided CSV: {filename}",
        filename=filename,
        items=items,
    )


async def list_run_evidence(
    session: AsyncSession,
    research_run_id: UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[Evidence]:
    """List evidence for a run with bounded, deterministic pagination."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")
    result = await session.scalars(
        select(Evidence)
        .where(Evidence.research_run_id == research_run_id)
        .order_by(Evidence.captured_at.desc(), Evidence.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())
