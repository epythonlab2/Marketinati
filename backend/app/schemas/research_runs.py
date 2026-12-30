"""Pydantic schemas for research-run API requests and responses."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.schemas.reproducibility import ReproducibilitySnapshot

ResearchRunStatusValue = Literal["queued", "running", "partial", "completed", "failed", "cancelled"]


class ResearchRunCreate(BaseModel):
    """Request body for starting a research run."""

    query: str = Field(min_length=1)
    geography: str | None = Field(default=None, max_length=240)
    idempotency_key: str | None = Field(default=None, max_length=128)
    timeout_seconds: int = Field(default=1800, gt=0)
    max_retries: int = Field(default=3, ge=0)
    ai_provider: str | None = Field(default=None, max_length=40)
    ai_model: str | None = Field(default=None, max_length=160)
    ai_model_version: str | None = Field(default=None, max_length=120)
    ai_settings: dict[str, Any] = Field(default_factory=dict)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        """Reject whitespace-only queries and normalize surrounding whitespace."""
        value = value.strip()
        if not value:
            raise ValueError("Research query must not be empty.")
        return value

    @field_validator("idempotency_key")
    @classmethod
    def validate_idempotency_key(cls, value: str | None) -> str | None:
        """Normalize optional idempotency keys and reject blank values."""
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Idempotency key must not be empty when provided.")
        return value


class ResearchRunResponse(BaseModel):
    """Research-run representation returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    run_number: int
    status: ResearchRunStatusValue
    idempotency_key: str | None
    query: str
    stage: str | None
    progress: dict[str, Any]
    retry_count: int
    max_retries: int
    timeout_at: datetime | None
    last_retry_at: datetime | None
    cancel_requested_at: datetime | None
    failure_reason: str | None
    geography: str | None
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None
    ai_provider: str | None
    ai_model: str | None
    ai_model_version: str | None
    ai_settings: dict[str, Any]
    recovery_metadata: dict[str, Any]
    reproducibility_snapshot: ReproducibilitySnapshot = Field(
        default_factory=lambda: ReproducibilitySnapshot(
            schema_version=0,
            status="legacy_unknown",
        )
    )
    created_at: datetime
    updated_at: datetime
