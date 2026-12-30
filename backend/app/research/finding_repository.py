"""Database operations for research findings and evidence links."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from math import isfinite
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from backend.app.models import Evidence, Finding

FINDING_CLASSIFICATIONS = frozenset({"fact", "interpretation", "estimate", "hypothesis", "unknown"})
FINDING_CONFIDENCE_LEVELS = frozenset({"low", "medium", "high"})
FINDING_SUPPORT_STATUSES = frozenset({"supported", "partial", "unsupported"})
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


def _validate_uuid(value: UUID, field_name: str) -> None:
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} must be a UUID.")


def _validate_pagination(limit: int, offset: int) -> None:
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_PAGE_SIZE:
        raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}.")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("offset must be a non-negative integer.")


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        if not isfinite(value):
            raise ValueError("JSON documents cannot contain non-finite numbers.")
        return value
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("JSON document mapping keys must be strings.")
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    raise ValueError(f"Unsupported JSON document value: {type(value).__name__}.")


def _validate_metadata(metadata_json: Mapping[str, Any] | None) -> dict[str, Any]:
    if metadata_json is not None and not isinstance(metadata_json, Mapping):
        raise ValueError("metadata_json must be a mapping.")
    safe = _json_safe(dict(metadata_json or {}))
    json.dumps(safe, allow_nan=False)
    return safe


async def create_finding(
    session: AsyncSession,
    *,
    research_run_id: UUID,
    title: str,
    claim: str,
    classification: str,
    confidence: str | None = None,
    support_status: str = "unsupported",
    limitations: str | None = None,
    metadata_json: Mapping[str, Any] | None = None,
    evidence_ids: Sequence[UUID] | None = None,
) -> Finding:
    """Add and flush a finding, linking only evidence from the same run."""
    _validate_uuid(research_run_id, "research_run_id")
    if not isinstance(title, str) or not title.strip() or len(title.strip()) > 240:
        raise ValueError("title must be a non-empty string of at most 240 characters.")
    if not isinstance(claim, str) or not claim.strip():
        raise ValueError("claim must be a non-empty string.")
    if not isinstance(classification, str) or classification not in FINDING_CLASSIFICATIONS:
        raise ValueError("classification is not supported by the finding model.")
    if confidence is not None and (
        not isinstance(confidence, str) or confidence not in FINDING_CONFIDENCE_LEVELS
    ):
        raise ValueError("confidence must be low, medium, or high.")
    if not isinstance(support_status, str) or support_status not in FINDING_SUPPORT_STATUSES:
        raise ValueError("support_status is not supported by the finding model.")
    if limitations is not None and not isinstance(limitations, str):
        raise ValueError("limitations must be a string when provided.")
    safe_metadata = _validate_metadata(metadata_json)

    ids = list(evidence_ids or [])
    if any(not isinstance(item, UUID) for item in ids):
        raise ValueError("Every evidence_id must be a UUID.")
    if len(ids) != len(set(ids)):
        raise ValueError("evidence_ids must not contain duplicates.")

    evidence_items: list[Evidence] = []
    if ids:
        result = await session.scalars(
            select(Evidence).where(
                Evidence.id.in_(ids),
                Evidence.research_run_id == research_run_id,
            )
        )
        evidence_items = list(result.all())
        if len(evidence_items) != len(ids):
            raise ValueError("Every evidence_id must belong to the same research run.")

    finding = Finding(
        research_run_id=research_run_id,
        title=title.strip(),
        claim=claim.strip(),
        classification=classification,
        confidence=confidence,
        support_status=support_status,
        limitations=limitations.strip() if limitations is not None else None,
        metadata_json=safe_metadata,
    )
    finding.evidence_items = evidence_items
    session.add(finding)
    await session.flush()
    return finding


async def get_finding(session: AsyncSession, finding_id: UUID) -> Finding | None:
    """Return one finding by UUID, or None when it does not exist."""
    _validate_uuid(finding_id, "finding_id")
    result = await session.scalar(
        select(Finding)
        .options(selectinload(Finding.evidence_items))
        .where(Finding.id == finding_id)
    )
    return result


async def list_findings(
    session: AsyncSession,
    *,
    research_run_id: UUID,
    limit: int = DEFAULT_PAGE_SIZE,
    offset: int = 0,
    classification: str | None = None,
    support_status: str | None = None,
) -> list[Finding]:
    """Return a stable, bounded page of findings for one research run."""
    _validate_uuid(research_run_id, "research_run_id")
    _validate_pagination(limit, offset)
    if classification is not None and (
        not isinstance(classification, str) or classification not in FINDING_CLASSIFICATIONS
    ):
        raise ValueError("classification is not supported by the finding model.")
    if support_status is not None and (
        not isinstance(support_status, str) or support_status not in FINDING_SUPPORT_STATUSES
    ):
        raise ValueError("support_status is not supported by the finding model.")

    statement = (
        select(Finding)
        .options(selectinload(Finding.evidence_items))
        .where(Finding.research_run_id == research_run_id)
    )
    if classification is not None:
        statement = statement.where(Finding.classification == classification)
    if support_status is not None:
        statement = statement.where(Finding.support_status == support_status)
    statement = statement.order_by(Finding.created_at.desc(), Finding.id.desc())
    result = await session.scalars(statement.limit(limit).offset(offset))
    return list(result.all())
