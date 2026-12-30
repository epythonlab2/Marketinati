"""Pydantic schemas for research projects."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


ProjectStatus = Literal["active", "archived"]


class ProjectCreate(BaseModel):
    """Request body for creating a research project."""

    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    industry: str | None = Field(default=None, max_length=120)
    geography: str | None = Field(default=None, max_length=240)
    status: ProjectStatus = "active"
    settings: dict[str, Any] = Field(default_factory=dict)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        """Reject whitespace-only names and normalize surrounding whitespace."""
        value = value.strip()
        if not value:
            raise ValueError("Project name must not be empty.")
        return value


class ProjectResponse(BaseModel):
    """Project representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    industry: str | None
    geography: str | None
    status: ProjectStatus
    settings: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Paginated project collection."""

    items: list[ProjectResponse]
    limit: int
    offset: int
