"""Request and response contracts for Wikidata retrieval."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.app.research.wikidata import MAX_RESULTS


class WikidataRetrievalRequest(BaseModel):
    """Bounded entity-label search for one active research run."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    research_run_id: UUID
    search_term: str = Field(min_length=2, max_length=100)
    limit: int = Field(default=10, ge=1, le=MAX_RESULTS)

    @field_validator("search_term")
    @classmethod
    def validate_search_term(cls, value: str) -> str:
        value = value.strip()
        if any(ord(char) < 32 for char in value):
            raise ValueError("search_term must contain printable characters.")
        return value


class WikidataRetrievalResponse(BaseModel):
    """Recorded result of one Wikidata retrieval operation."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: UUID
    status: Literal[
        "success", "empty", "unavailable", "rate_limited", "invalid", "blocked", "failed"
    ]
    entity_count: int = 0
    evidence_created: int = 0
    evidence_existing: int = 0
    request_count: int = 0
    error_code: str | None = None
    message: str
    collected_at: datetime | None = None
