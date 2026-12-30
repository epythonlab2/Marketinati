"""Typed contracts for registering and inspecting research sources."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.research.source_registry import EligibilityResult, SourceRegistryMetadata


class SourceCreate(BaseModel):
    """Register public source metadata; this never triggers retrieval."""

    title: str = Field(min_length=1, max_length=500)
    registry: SourceRegistryMetadata

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Source title must not be empty.")
        return value


class SourceResponse(BaseModel):
    """Registered source and its recorded eligibility assessment."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    canonical_url: str | None
    source_origin: str
    title: str | None
    publisher: str | None
    source_type: str
    fetch_status: str
    first_seen_at: datetime
    last_fetched_at: datetime | None
    metadata_json: dict[str, Any]
    eligibility: EligibilityResult | None = None


class SourceListResponse(BaseModel):
    items: list[SourceResponse]
    limit: int
    offset: int
