"""Versioned API for registering and inspecting source metadata."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.research.project_repository import get_project
from backend.app.research.run_repository import get_research_run
from backend.app.research.source_registry import SourceOrigin, evaluate_source_eligibility
from backend.app.research.source_repository import create_source, get_source, list_sources
from backend.app.schemas.sources import SourceCreate, SourceListResponse, SourceResponse

router = APIRouter()


def _source_response(record) -> SourceResponse:
    metadata = record.metadata_json or {}
    return SourceResponse(
        id=record.id,
        project_id=record.project_id,
        canonical_url=record.canonical_url,
        source_origin=record.source_origin,
        title=record.title,
        publisher=record.publisher,
        source_type=record.source_type,
        fetch_status=record.fetch_status,
        first_seen_at=record.first_seen_at,
        last_fetched_at=record.last_fetched_at,
        metadata_json=metadata,
        eligibility=metadata.get("eligibility"),
    )


@router.post(
    "/projects/{project_id}/sources",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_source_endpoint(
    project_id: UUID,
    payload: SourceCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SourceResponse:
    """Register public source metadata without retrieving the source."""
    metadata = payload.registry
    if metadata.origin != SourceOrigin.PUBLIC:
        raise AppError(
            422,
            "invalid_source_origin",
            "User-provided material must use the dedicated evidence import endpoints.",
        )
    if not metadata.canonical_location:
        raise AppError(
            422,
            "missing_source_location",
            "A canonical HTTP(S) source location is required.",
        )
    try:
        async with session.begin():
            if await get_project(session, project_id) is None:
                raise AppError(404, "project_not_found", "The project does not exist.")
            eligibility = evaluate_source_eligibility(metadata)
            record = await create_source(
                session,
                project_id=project_id,
                canonical_url=metadata.canonical_location,
                title=payload.title,
                publisher=metadata.publisher,
                source_type=metadata.category,
                metadata_json={
                    "registry": metadata.model_dump(mode="json"),
                    "eligibility": eligibility.model_dump(mode="json"),
                    "retrieval_performed": False,
                },
                terms_reviewed=bool(
                    metadata.world_bank_approval and metadata.world_bank_approval.approved
                ),
            )
    except ValueError as exc:
        raise AppError(422, "invalid_source", str(exc)) from exc
    return _source_response(record)


@router.get("/projects/{project_id}/sources", response_model=SourceListResponse)
async def list_project_sources_endpoint(
    project_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    run_id: UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SourceListResponse:
    """List sources in a project, optionally limited to evidence used by one run."""
    if await get_project(session, project_id) is None:
        raise AppError(404, "project_not_found", "The project does not exist.")
    if run_id is not None:
        run = await get_research_run(session, run_id)
        if run is None:
            raise AppError(404, "research_run_not_found", "The research run does not exist.")
        if run.project_id != project_id:
            raise AppError(
                409,
                "research_run_project_mismatch",
                "The research run does not belong to the requested project.",
            )
    records = await list_sources(
        session, project_id=project_id, research_run_id=run_id, limit=limit, offset=offset
    )
    return SourceListResponse(
        items=[_source_response(record) for record in records], limit=limit, offset=offset
    )


@router.get("/sources/{source_id}", response_model=SourceResponse)
async def get_source_endpoint(
    source_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> SourceResponse:
    """Retrieve one registered source by UUID."""
    record = await get_source(session, source_id)
    if record is None:
        raise AppError(404, "source_not_found", "The source does not exist.")
    return _source_response(record)
