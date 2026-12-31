"""API endpoint for policy-gated Wikidata entity retrieval."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.research.evidence_repository import persist_normalized_evidence
from backend.app.research.normalization import RawSourceRecord, normalize_record
from backend.app.research.run_repository import get_research_run
from backend.app.research.source_repository import get_source
from backend.app.research.wikidata import WikidataAdapter, WikidataRequest, WikidataRetrievalError
from backend.app.research.wikidata_repository import (
    create_wikidata_attempt,
    finish_wikidata_attempt,
    list_wikidata_attempts,
)
from backend.app.schemas.wikidata import WikidataRetrievalRequest, WikidataRetrievalResponse

router = APIRouter()


def _status(code: str) -> str:
    if code in {"source_not_approved", "source_not_eligible"}:
        return "blocked"
    if code == "rate_limited":
        return "rate_limited"
    if code in {"network_unavailable", "upstream_unavailable"}:
        return "unavailable"
    if code.startswith("malformed") or code in {
        "invalid_entity",
        "response_too_large",
        "redirect_rejected",
        "unsafe_destination",
    }:
        return "invalid"
    return "failed"


@router.post("/sources/{source_id}/wikidata/retrieve", response_model=WikidataRetrievalResponse)
async def retrieve_wikidata_evidence(
    source_id: UUID,
    payload: WikidataRetrievalRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WikidataRetrievalResponse:
    """Collect approved Wikidata entity matches and persist source provenance."""
    request = WikidataRequest(payload.search_term, payload.limit)
    async with session.begin():
        source = await get_source(session, source_id)
        if source is None:
            raise AppError(404, "source_not_found", "The source does not exist.")
        run = await get_research_run(session, payload.research_run_id)
        if run is None:
            raise AppError(404, "research_run_not_found", "The research run does not exist.")
        if run.project_id != source.project_id:
            raise AppError(
                409,
                "source_run_project_mismatch",
                "The source and research run must belong to the same project.",
            )
        if run.status not in {"queued", "running", "partial"}:
            raise AppError(
                409,
                "research_run_not_active",
                "Evidence can only be collected for an active research run.",
            )
        attempt = await create_wikidata_attempt(
            session, source_id=source.id, research_run_id=run.id, search_term=request.search_term
        )
        try:
            collection = await WikidataAdapter().collect(source, request)
        except WikidataRetrievalError as exc:
            status = _status(exc.code)
            await finish_wikidata_attempt(
                session,
                attempt,
                status=status,
                request_count=exc.request_count,
                http_status=exc.http_status,
                error_code=exc.code,
                metadata_json={"message": str(exc)},
            )
            source.fetch_status = "blocked" if status == "blocked" else "failed"
            source.last_http_status = exc.http_status
            return WikidataRetrievalResponse(
                attempt_id=attempt.id,
                status=status,
                request_count=exc.request_count,
                error_code=exc.code,
                message=str(exc),
            )

        source.metadata_json["registry"]
        created = existing = 0
        for entity in collection.entities:
            content = json.dumps(entity, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            record = normalize_record(
                RawSourceRecord(
                    content=content,
                    research_run_id=run.id,
                    source_id=source.id,
                    canonical_url=entity["entity_url"],
                    captured_at=collection.collected_at,
                    extraction_metadata={
                        "adapter_id": "wikidata_sparql",
                        "entity_id": entity["entity_id"],
                        "label": entity["label"],
                    },
                    evidence_type="observation",
                    locator=entity["entity_id"],
                    publisher="Wikidata",
                    source_metadata={
                        "license_identifier": "CC0 1.0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                        "attribution": "Wikidata, retrieved via the Wikidata Query Service.",
                        "retrieved_at": collection.collected_at.isoformat(),
                        "query_endpoint": "https://query.wikidata.org/sparql",
                    },
                )
            )
            if not record.is_valid:
                raise AppError(
                    502,
                    "invalid_normalized_evidence",
                    "Wikidata entity failed evidence validation.",
                )
            _, was_created = await persist_normalized_evidence(session, record)
            if was_created:
                created += 1
            else:
                existing += 1

        await finish_wikidata_attempt(
            session,
            attempt,
            status=collection.outcome,
            request_count=collection.request_count,
            result_count=len(collection.entities),
            http_status=200,
            request_url=collection.request_url,
            metadata_json={
                "license_identifier": "CC0 1.0",
                "attribution": "Wikidata",
                "limitations": [
                    (
                        "Community-maintained and incomplete; absence is not evidence "
                        "of non-existence."
                    ),
                    "Entity presence does not establish market demand or business activity.",
                ],
            },
        )
        source.fetch_status = "success"
        source.last_fetched_at = collection.collected_at
        source.last_http_status = 200
        return WikidataRetrievalResponse(
            attempt_id=attempt.id,
            status=collection.outcome,
            entity_count=len(collection.entities),
            evidence_created=created,
            evidence_existing=existing,
            request_count=collection.request_count,
            message="No matching entities were returned."
            if collection.outcome == "empty"
            else "Wikidata entity evidence was collected with provenance.",
            collected_at=collection.collected_at,
        )


@router.get("/sources/{source_id}/wikidata/fetch-attempts")
async def list_wikidata_fetch_attempts(
    source_id: UUID, session: Annotated[AsyncSession, Depends(get_db_session)], limit: int = 20
) -> dict:
    source = await get_source(session, source_id)
    if source is None:
        raise AppError(404, "source_not_found", "The source does not exist.")
    try:
        attempts = await list_wikidata_attempts(session, source_id=source_id, limit=limit)
    except ValueError as exc:
        raise AppError(422, "invalid_pagination", str(exc)) from exc
    return {
        "items": [
            {
                "id": str(item.id),
                "source_id": str(item.source_id),
                "research_run_id": str(item.research_run_id),
                "search_term": item.search_term,
                "status": item.status,
                "request_count": item.request_count,
                "http_status": item.http_status,
                "error_code": item.error_code,
                "result_count": item.result_count,
                "started_at": item.started_at,
                "completed_at": item.completed_at,
                "request_url": item.request_url,
                "metadata_json": item.metadata_json,
                "created_at": item.created_at,
                "updated_at": item.updated_at,
            }
            for item in attempts
        ],
        "limit": limit,
    }
