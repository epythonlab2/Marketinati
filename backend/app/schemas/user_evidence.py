"""Request and response schemas for user-provided evidence."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UserNoteCreate(BaseModel):
    """A manually entered note; URLs are stored as references and never fetched."""

    title: str = Field(min_length=1, max_length=240)
    content: str = Field(min_length=1, max_length=20_000)
    context: str | None = Field(default=None, max_length=20_000)
    reference_url: str | None = Field(default=None, max_length=2_000)


class EvidenceResponse(BaseModel):
    """Evidence with explicit provenance and supplied import metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    research_run_id: UUID
    source_id: UUID
    evidence_type: str
    content: str
    content_hash: str
    locator: str | None
    captured_at: datetime
    published_at: datetime | None
    metadata_json: dict[str, Any]
