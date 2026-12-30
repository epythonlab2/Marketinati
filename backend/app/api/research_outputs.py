"""Versioned API endpoints for findings, competitors, and reports."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db_session
from backend.app.core.errors import AppError
from backend.app.research.competitor_repository import (
    create_competitor,
    get_competitor,
    list_competitors,
)
from backend.app.research.finding_repository import create_finding, get_finding, list_findings
from backend.app.research.project_repository import get_project
from backend.app.research.report_repository import create_report, get_report, list_reports
from backend.app.research.run_repository import get_research_run
from backend.app.schemas.research_outputs import (
    CompetitorCreate,
    CompetitorListResponse,
    CompetitorResponse,
    FindingCreate,
    FindingListResponse,
    FindingResponse,
    ReportCreate,
    ReportListResponse,
    ReportResponse,
)

router = APIRouter()


def _finding_response(record) -> FindingResponse:
    return FindingResponse(
        id=record.id,
        research_run_id=record.research_run_id,
        title=record.title,
        claim=record.claim,
        classification=record.classification,
        confidence=record.confidence,
        support_status=record.support_status,
        limitations=record.limitations,
        metadata_json=record.metadata_json,
        evidence_ids=[item.id for item in record.evidence_items],
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


@router.post(
    "/research-runs/{run_id}/findings",
    response_model=FindingResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_finding_endpoint(
    run_id: UUID,
    payload: FindingCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> FindingResponse:
    """Create a finding and validate every linked evidence item belongs to this run."""
    try:
        async with session.begin():
            run = await get_research_run(session, run_id)
            if run is None:
                raise AppError(404, "research_run_not_found", "The research run does not exist.")
            record = await create_finding(
                session,
                research_run_id=run_id,
                title=payload.title,
                claim=payload.claim,
                classification=payload.classification,
                confidence=payload.confidence,
                support_status=payload.support_status,
                limitations=payload.limitations,
                metadata_json=payload.metadata_json,
                evidence_ids=payload.evidence_ids,
            )
    except ValueError as exc:
        raise AppError(422, "invalid_finding", str(exc)) from exc
    return _finding_response(record)


@router.get("/research-runs/{run_id}/findings", response_model=FindingListResponse)
async def list_findings_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    classification: str | None = None,
    support_status: str | None = None,
) -> FindingListResponse:
    """List findings for a run with bounded pagination and optional filters."""
    if await get_research_run(session, run_id) is None:
        raise AppError(404, "research_run_not_found", "The research run does not exist.")
    try:
        records = await list_findings(
            session,
            research_run_id=run_id,
            limit=limit,
            offset=offset,
            classification=classification,
            support_status=support_status,
        )
    except ValueError as exc:
        raise AppError(422, "invalid_finding_filter", str(exc)) from exc
    return FindingListResponse(
        items=[_finding_response(record) for record in records], limit=limit, offset=offset
    )


@router.get("/findings/{finding_id}", response_model=FindingResponse)
async def get_finding_endpoint(
    finding_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> FindingResponse:
    """Retrieve one finding with linked evidence identifiers."""
    record = await get_finding(session, finding_id)
    if record is None:
        raise AppError(404, "finding_not_found", "The finding does not exist.")
    return _finding_response(record)


@router.post(
    "/projects/{project_id}/research-runs/{run_id}/competitors",
    response_model=CompetitorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_competitor_endpoint(
    project_id: UUID,
    run_id: UUID,
    payload: CompetitorCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CompetitorResponse:
    """Create a competitor only within the supplied project and research run."""
    try:
        async with session.begin():
            project = await get_project(session, project_id)
            if project is None:
                raise AppError(404, "project_not_found", "The project does not exist.")
            run = await get_research_run(session, run_id)
            if run is None:
                raise AppError(404, "research_run_not_found", "The research run does not exist.")
            if run.project_id != project_id:
                raise AppError(
                    409,
                    "research_run_project_mismatch",
                    "The research run does not belong to the requested project.",
                )
            record = await create_competitor(
                session,
                project_id=project_id,
                research_run_id=run_id,
                name=payload.name,
                website_url=payload.website_url,
                description=payload.description,
                geography=payload.geography,
                pricing_summary=payload.pricing_summary,
                status=payload.status,
                strengths=payload.strengths,
                weaknesses=payload.weaknesses,
                metadata_json=payload.metadata_json,
            )
    except ValueError as exc:
        raise AppError(422, "invalid_competitor", str(exc)) from exc
    return CompetitorResponse.model_validate(record)


@router.get("/projects/{project_id}/competitors", response_model=CompetitorListResponse)
async def list_competitors_endpoint(
    project_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    run_id: UUID | None = None,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> CompetitorListResponse:
    """List competitors for a project, optionally restricted to one of its runs."""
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
    try:
        records = await list_competitors(
            session,
            project_id=project_id,
            research_run_id=run_id,
            limit=limit,
            offset=offset,
            status=status_filter,
        )
    except ValueError as exc:
        raise AppError(422, "invalid_competitor_filter", str(exc)) from exc
    return CompetitorListResponse(
        items=[CompetitorResponse.model_validate(item) for item in records],
        limit=limit,
        offset=offset,
    )


@router.get("/competitors/{competitor_id}", response_model=CompetitorResponse)
async def get_competitor_endpoint(
    competitor_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CompetitorResponse:
    """Retrieve one competitor by UUID."""
    record = await get_competitor(session, competitor_id)
    if record is None:
        raise AppError(404, "competitor_not_found", "The competitor does not exist.")
    return CompetitorResponse.model_validate(record)


@router.post(
    "/research-runs/{run_id}/reports",
    response_model=ReportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_report_endpoint(
    run_id: UUID,
    payload: ReportCreate,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ReportResponse:
    """Persist supplied report content; this endpoint does not generate reports."""
    try:
        async with session.begin():
            if await get_research_run(session, run_id) is None:
                raise AppError(404, "research_run_not_found", "The research run does not exist.")
            record = await create_report(
                session,
                research_run_id=run_id,
                title=payload.title,
                status=payload.status,
                format=payload.format,
                content=payload.content,
                generated_at=payload.generated_at,
            )
    except ValueError as exc:
        raise AppError(422, "invalid_report", str(exc)) from exc
    return ReportResponse.model_validate(record)


@router.get("/research-runs/{run_id}/reports", response_model=ReportListResponse)
async def list_reports_endpoint(
    run_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    format_filter: Annotated[str | None, Query(alias="format")] = None,
) -> ReportListResponse:
    """List reports for one run with bounded pagination and optional filters."""
    if await get_research_run(session, run_id) is None:
        raise AppError(404, "research_run_not_found", "The research run does not exist.")
    try:
        records = await list_reports(
            session,
            research_run_id=run_id,
            limit=limit,
            offset=offset,
            status=status_filter,
            format=format_filter,
        )
    except ValueError as exc:
        raise AppError(422, "invalid_report_filter", str(exc)) from exc
    return ReportListResponse(
        items=[ReportResponse.model_validate(item) for item in records], limit=limit, offset=offset
    )


@router.get("/reports/{report_id}", response_model=ReportResponse)
async def get_report_endpoint(
    report_id: UUID,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> ReportResponse:
    """Retrieve one structured report by UUID."""
    record = await get_report(session, report_id)
    if record is None:
        raise AppError(404, "report_not_found", "The report does not exist.")
    return ReportResponse.model_validate(record)
