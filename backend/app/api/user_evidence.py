"""API endpoints for manual notes and CSV evidence imports."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.models import Evidence
from backend.app.research.user_evidence import (
    UserEvidenceValidationError,
    create_user_note,
    import_user_csv,
    list_run_evidence,
)
from backend.app.schemas.user_evidence import EvidenceResponse, UserNoteCreate

router = APIRouter()


def _response(record: Evidence) -> EvidenceResponse:
    return EvidenceResponse.model_validate(record)


@router.post(
    "/projects/{project_id}/research-runs/{run_id}/evidence/notes",
    response_model=list[EvidenceResponse],
    status_code=status.HTTP_201_CREATED,
)
async def create_user_note_endpoint(
    project_id: UUID,
    run_id: UUID,
    payload: UserNoteCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[EvidenceResponse]:
    """Add one user-provided note without retrieving any supplied URL."""
    try:
        async with session.begin():
            records = await create_user_note(
                session,
                project_id=project_id,
                research_run_id=run_id,
                title=payload.title,
                content=payload.content,
                context=payload.context,
                reference_url=payload.reference_url,
            )
    except LookupError as exc:
        raise AppError(404, "research_scope_not_found", str(exc)) from exc
    except UserEvidenceValidationError as exc:
        raise AppError(422, "invalid_user_evidence", str(exc)) from exc
    return [_response(record) for record in records]


@router.post(
    "/projects/{project_id}/research-runs/{run_id}/evidence/csv",
    response_model=list[EvidenceResponse],
    status_code=status.HTTP_201_CREATED,
)
async def import_user_csv_endpoint(
    project_id: UUID,
    run_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> list[EvidenceResponse]:
    """Import a bounded raw CSV request body; no multipart dependency is required."""
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "text/csv":
        raise AppError(415, "unsupported_media_type", "Send the CSV body as text/csv.")
    filename = request.headers.get("x-filename", "").strip()
    if not filename:
        raise AppError(422, "missing_filename", "The X-Filename header is required.")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > 2 * 1024 * 1024:
            raise AppError(413, "evidence_file_too_large", "CSV files must not exceed 2 MiB.")
        chunks.append(chunk)
    payload = b"".join(chunks)
    try:
        async with session.begin():
            records = await import_user_csv(
                session,
                project_id=project_id,
                research_run_id=run_id,
                filename=filename,
                payload=payload,
            )
    except LookupError as exc:
        raise AppError(404, "research_scope_not_found", str(exc)) from exc
    except UserEvidenceValidationError as exc:
        raise AppError(422, "invalid_user_evidence", str(exc)) from exc
    return [_response(record) for record in records]


@router.get("/research-runs/{run_id}/evidence", response_model=list[EvidenceResponse])
async def list_run_evidence_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[EvidenceResponse]:
    """List evidence for a run with bounded, deterministic pagination."""
    from backend.app.research.run_repository import get_research_run

    run = await get_research_run(session, run_id)
    if run is None:
        raise AppError(404, "research_run_not_found", "The requested research run does not exist.")
    records = await list_run_evidence(session, run_id, limit=limit, offset=offset)
    return [_response(record) for record in records]
