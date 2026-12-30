"""Project management API endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.research.project_repository import create_project, get_project, list_projects
from backend.app.schemas.projects import ProjectCreate, ProjectListResponse, ProjectResponse

router = APIRouter(prefix="/projects")


@router.post(
    "",
    response_model=ProjectResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_project_endpoint(
    payload: ProjectCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectResponse:
    """Create a project and commit the request transaction."""
    try:
        async with session.begin():
            project = await create_project(
                session,
                name=payload.name,
                description=payload.description,
                industry=payload.industry,
                geography=payload.geography,
                status=payload.status,
                settings=payload.settings,
            )
    except IntegrityError as exc:
        raise AppError(
            status_code=409,
            code="project_conflict",
            message="The project could not be created because it conflicts with existing data.",
        ) from exc
    return ProjectResponse.model_validate(project)


@router.get("", response_model=ProjectListResponse)
async def list_projects_endpoint(
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    project_status: Annotated[
        str | None, Query(alias="status", pattern="^(active|archived)$")
    ] = None,
) -> ProjectListResponse:
    """Return a page of projects, optionally filtered by status."""
    projects = await list_projects(
        session,
        limit=limit,
        offset=offset,
        status=project_status,
    )
    return ProjectListResponse(items=projects, limit=limit, offset=offset)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project_endpoint(
    project_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ProjectResponse:
    """Return one project by UUID."""
    project = await get_project(session, project_id)
    if project is None:
        raise AppError(404, "project_not_found", "The requested project does not exist.")
    return ProjectResponse.model_validate(project)
