"""Pydantic contracts for findings, competitors, and research reports."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

FindingClassification = Literal["fact", "interpretation", "estimate", "hypothesis", "unknown"]
FindingConfidence = Literal["low", "medium", "high"]
FindingSupportStatus = Literal["supported", "partial", "unsupported"]
CompetitorStatus = Literal["active", "inactive", "unknown"]
ReportStatus = Literal["draft", "ready", "failed"]
ReportFormat = Literal["json", "markdown"]


class FindingCreate(BaseModel):
    """Create a finding with optional evidence links from the same run."""

    title: str = Field(min_length=1, max_length=240)
    claim: str = Field(min_length=1)
    classification: FindingClassification
    confidence: FindingConfidence | None = None
    support_status: FindingSupportStatus = "unsupported"
    limitations: str | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[UUID] = Field(default_factory=list, max_length=100)

    @field_validator("title", "claim")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("This field must not be empty.")
        return value


class FindingResponse(BaseModel):
    """Finding plus the identifiers of its linked evidence."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_run_id: UUID
    title: str
    claim: str
    classification: FindingClassification
    confidence: FindingConfidence | None
    support_status: FindingSupportStatus
    limitations: str | None
    metadata_json: dict[str, Any]
    evidence_ids: list[UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class FindingListResponse(BaseModel):
    items: list[FindingResponse]
    limit: int
    offset: int


class CompetitorCreate(BaseModel):
    """Create a competitor observation tied to a project and run."""

    name: str = Field(min_length=1, max_length=200)
    website_url: str | None = Field(default=None, max_length=2_000)
    description: str | None = None
    geography: str | None = Field(default=None, max_length=240)
    pricing_summary: str | None = None
    status: CompetitorStatus = "unknown"
    strengths: list[str] = Field(default_factory=list, max_length=50)
    weaknesses: list[str] = Field(default_factory=list, max_length=50)
    metadata_json: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Competitor name must not be empty.")
        return value


class CompetitorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    research_run_id: UUID
    name: str
    website_url: str | None
    description: str | None
    geography: str | None
    pricing_summary: str | None
    status: CompetitorStatus
    strengths: list[str]
    weaknesses: list[str]
    metadata_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class CompetitorListResponse(BaseModel):
    items: list[CompetitorResponse]
    limit: int
    offset: int


class ReportCreate(BaseModel):
    """Create a structured report record; this endpoint does not generate content."""

    title: str = Field(min_length=1, max_length=240)
    status: ReportStatus = "draft"
    format: ReportFormat = "json"
    content: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime | None = None

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Report title must not be empty.")
        return value


class ReportResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_run_id: UUID
    title: str
    status: ReportStatus
    format: ReportFormat
    content: dict[str, Any]
    generated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReportListResponse(BaseModel):
    items: list[ReportResponse]
    limit: int
    offset: int
