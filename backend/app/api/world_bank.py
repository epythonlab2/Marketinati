"""API endpoint for the approved World Bank Indicators adapter."""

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
from backend.app.research.world_bank import (
    WorldBankIndicatorsAdapter,
    WorldBankRequest,
    WorldBankRetrievalError,
)
from backend.app.research.world_bank_repository import (
    create_fetch_attempt,
    finish_fetch_attempt,
    list_fetch_attempts,
)
from backend.app.schemas.world_bank import (
    WorldBankRetrievalRequest,
    WorldBankRetrievalResponse,
)

router = APIRouter()


def _failure_status(code: str) -> str:
    if code in {
        "source_not_approved",
        "source_not_eligible",
        "dataset_not_approved",
        "geography_not_approved",
        "indicator_not_approved",
    }:
        return "blocked"
    if code == "rate_limited":
        return "rate_limited"
    if code in {"network_unavailable", "upstream_unavailable"}:
        return "unavailable"
    if code.startswith("malformed") or code in {
        "invalid_observation",
        "observation_mismatch",
        "response_too_large",
        "redirect_rejected",
        "unsafe_destination",
        "pagination_limit",
    }:
        return "invalid"
    return "failed"


@router.post(
    "/sources/{source_id}/world-bank/retrieve",
    response_model=WorldBankRetrievalResponse,
)
async def retrieve_world_bank_evidence(
    source_id: UUID,
    payload: WorldBankRetrievalRequest,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WorldBankRetrievalResponse:
    """Collect one approved World Bank indicator series and persist provenance."""
    request = WorldBankRequest(
        country_code=payload.country_code,
        indicator_code=payload.indicator_code,
        start_year=payload.start_year,
        end_year=payload.end_year,
    )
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

        attempt = await create_fetch_attempt(
            session,
            source_id=source.id,
            research_run_id=run.id,
            country_code=request.country_code,
            indicator_code=request.indicator_code,
            start_year=request.start_year,
            end_year=request.end_year,
        )
        try:
            collection = await WorldBankIndicatorsAdapter().collect(source, request)
        except WorldBankRetrievalError as exc:
            status = _failure_status(exc.code)
            await finish_fetch_attempt(
                session,
                attempt,
                status=status,
                attempt_count=exc.request_count,
                http_status=exc.http_status,
                error_code=exc.code,
                metadata_json={"message": str(exc)},
            )
            source.fetch_status = "blocked" if status == "blocked" else "failed"
            source.last_http_status = exc.http_status
            return WorldBankRetrievalResponse(
                attempt_id=attempt.id,
                status=status,
                request_count=exc.request_count,
                error_code=exc.code,
                message=str(exc),
            )

        approval = source.metadata_json["registry"]["world_bank_approval"]
        created = 0
        existing = 0
        for item in collection.observations:
            indicator = item["indicator"]
            country = item.get("country") or {}
            evidence_content = json.dumps(
                {
                    "year": item["date"],
                    "value": item.get("value"),
                    "unit": item.get("unit"),
                    "observation_status": item.get("obs_status"),
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            record = normalize_record(
                RawSourceRecord(
                    content=evidence_content,
                    research_run_id=run.id,
                    source_id=source.id,
                    canonical_url=collection.request_url,
                    captured_at=collection.collected_at,
                    extraction_metadata={
                        "adapter_id": "world_bank_indicators_v2",
                        "country_code": request.country_code,
                        "indicator_code": request.indicator_code,
                        "indicator_name": indicator.get("value"),
                        "observation_year": item["date"],
                        "unit": item.get("unit"),
                        "observation_status": item.get("obs_status"),
                        "decimal": item.get("decimal"),
                    },
                    evidence_type="statistic",
                    locator=item["date"],
                    publisher="World Bank",
                    geography={
                        "country_code": request.country_code,
                        "country_name": country.get("value", request.country_code),
                    },
                    source_metadata={
                        "dataset_name": approval["dataset_name"],
                        "dataset_source_id": approval["dataset_source_id"],
                        "license_identifier": approval["license_identifier"],
                        "license_url": approval["license_url"],
                        "license_verified_at": approval["verified_at"],
                        "attribution": approval["attribution"],
                        "indicator_code": request.indicator_code,
                    },
                )
            )
            if not record.is_valid:
                raise AppError(
                    502,
                    "invalid_normalized_evidence",
                    "World Bank observations failed evidence validation.",
                )
            _, was_created = await persist_normalized_evidence(session, record)
            if was_created:
                created += 1
            else:
                existing += 1

        outcome = collection.outcome
        await finish_fetch_attempt(
            session,
            attempt,
            status=outcome,
            attempt_count=collection.request_count,
            result_count=collection.total_records,
            http_status=200,
            request_url=collection.request_url,
            metadata_json={
                "dataset_name": approval["dataset_name"],
                "dataset_source_id": approval["dataset_source_id"],
                "license_identifier": approval["license_identifier"],
                "license_url": approval["license_url"],
                "license_verified_at": approval["verified_at"],
                "attribution": approval["attribution"],
                "pages_read": collection.pages_read,
            },
        )
        source.fetch_status = "success"
        source.last_fetched_at = collection.collected_at
        source.last_http_status = 200
        return WorldBankRetrievalResponse(
            attempt_id=attempt.id,
            status=outcome,
            observation_count=collection.total_records,
            evidence_created=created,
            evidence_existing=existing,
            request_count=collection.request_count,
            message=(
                "No observations were returned for the requested period."
                if outcome == "empty"
                else "World Bank observations were collected and linked to the research run."
            ),
            collected_at=collection.collected_at,
        )


@router.get("/sources/{source_id}/fetch-attempts")
async def list_source_fetch_attempts(
    source_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: int = 20,
) -> dict:
    """List recent source retrieval outcomes without exposing raw response bodies."""
    source = await get_source(session, source_id)
    if source is None:
        raise AppError(404, "source_not_found", "The source does not exist.")
    try:
        attempts = await list_fetch_attempts(session, source_id=source_id, limit=limit)
    except ValueError as exc:
        raise AppError(422, "invalid_pagination", str(exc)) from exc
    return {
        "items": [
            {
                "id": str(item.id),
                "source_id": str(item.source_id),
                "research_run_id": str(item.research_run_id),
                "adapter_id": item.adapter_id,
                "country_code": item.country_code,
                "indicator_code": item.indicator_code,
                "start_year": item.start_year,
                "end_year": item.end_year,
                "status": item.status,
                "attempt_count": item.attempt_count,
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
