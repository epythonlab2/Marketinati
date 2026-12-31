"""Research-run API endpoints and lifecycle actions."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.ai.factory import build_ai_run_metadata
from backend.app.core.config import get_settings
from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.research.project_repository import get_project
from backend.app.research.run_lifecycle import (
    InvalidResearchRunTransition,
    request_run_cancellation,
    retry_research_run,
)
from backend.app.research.run_repository import (
    create_or_get_active_research_run,
    get_active_research_run,
    get_research_run,
)
from backend.app.schemas.research_runs import ResearchRunCreate, ResearchRunResponse

router = APIRouter()


@router.post(
    "/projects/{project_id}/research-runs",
    response_model=ResearchRunResponse,
    status_code=status.HTTP_201_CREATED,
    responses={status.HTTP_200_OK: {"model": ResearchRunResponse}},
)
async def create_research_run_endpoint(
    project_id: UUID,
    payload: ResearchRunCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    response: Response,
) -> ResearchRunResponse:
    """Create or return an active idempotent research run."""
    try:
        async with session.begin():
            project = await get_project(session, project_id)
            if project is None:
                raise AppError(
                    404,
                    "project_not_found",
                    "The requested project does not exist.",
                )
            ai_metadata = build_ai_run_metadata(get_settings())
            run, created = await create_or_get_active_research_run(
                session,
                project_id=project_id,
                query=payload.query,
                idempotency_key=payload.idempotency_key,
                geography=payload.geography,
                timeout_seconds=payload.timeout_seconds,
                max_retries=payload.max_retries,
                **ai_metadata,
            )
    except IntegrityError as exc:
        raise AppError(
            409,
            "research_run_conflict",
            "The research run conflicts with an existing active run.",
        ) from exc
    except ValueError as exc:
        raise AppError(422, "invalid_research_run", str(exc)) from exc
    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return ResearchRunResponse.model_validate(run)


@router.get(
    "/projects/{project_id}/research-runs/active",
    response_model=ResearchRunResponse,
)
async def get_active_research_run_endpoint(
    project_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ResearchRunResponse:
    """Return the active research run for a project."""
    project = await get_project(session, project_id)
    if project is None:
        raise AppError(404, "project_not_found", "The requested project does not exist.")
    run = await get_active_research_run(session, project_id)
    if run is None:
        raise AppError(404, "active_research_run_not_found", "The project has no active run.")
    return ResearchRunResponse.model_validate(run)


@router.get("/research-runs/{run_id}", response_model=ResearchRunResponse)
async def get_research_run_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ResearchRunResponse:
    """Return one research run by UUID."""
    run = await get_research_run(session, run_id)
    if run is None:
        raise AppError(404, "research_run_not_found", "The requested research run does not exist.")
    return ResearchRunResponse.model_validate(run)


@router.post(
    "/research-runs/{run_id}/cancel",
    response_model=ResearchRunResponse,
)
async def cancel_research_run_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ResearchRunResponse:
    """Request cancellation of a queued, running, or partial run."""
    try:
        async with session.begin():
            run = await get_research_run(session, run_id, for_update=True)
            if run is None:
                raise AppError(
                    404,
                    "research_run_not_found",
                    "The requested research run does not exist.",
                )
            request_run_cancellation(run)
    except InvalidResearchRunTransition as exc:
        raise AppError(409, "invalid_research_run_transition", str(exc)) from exc
    return ResearchRunResponse.model_validate(run)


@router.post(
    "/research-runs/{run_id}/retry",
    response_model=ResearchRunResponse,
)
async def retry_research_run_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ResearchRunResponse:
    """Retry a failed run when its retry budget permits."""
    try:
        async with session.begin():
            run = await get_research_run(session, run_id, for_update=True)
            if run is None:
                raise AppError(
                    404,
                    "research_run_not_found",
                    "The requested research run does not exist.",
                )
            retry_research_run(run)
    except InvalidResearchRunTransition as exc:
        raise AppError(409, "invalid_research_run_transition", str(exc)) from exc
    return ResearchRunResponse.model_validate(run)
