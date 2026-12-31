"""Contracts for policy-gated World Bank evidence collection."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class WorldBankRetrievalRequest(BaseModel):
    """One approved country-indicator series and bounded year range."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    research_run_id: UUID
    country_code: str = Field(pattern=r"^[A-Za-z]{3}$")
    indicator_code: str = Field(pattern=r"^[A-Za-z0-9]{1,12}(\.[A-Za-z0-9]{1,12}){0,8}$")
    start_year: int = Field(ge=1)
    end_year: int = Field(ge=1)

    @field_validator("country_code", "indicator_code")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.upper()

    @field_validator("end_year")
    @classmethod
    def validate_end_year(cls, value: int) -> int:
        from datetime import UTC, datetime

        if value > datetime.now(UTC).year:
            raise ValueError("end_year cannot be in the future.")
        return value

    @model_validator(mode="after")
    def validate_range(self) -> "WorldBankRetrievalRequest":
        if self.start_year > self.end_year:
            raise ValueError("start_year must not be later than end_year.")
        return self


class WorldBankRetrievalResponse(BaseModel):
    """Recorded result of one retrieval request."""

    model_config = ConfigDict(extra="forbid")

    attempt_id: UUID
    status: Literal[
        "success", "empty", "unavailable", "rate_limited", "invalid", "blocked", "failed"
    ]
    observation_count: int = 0
    evidence_created: int = 0
    evidence_existing: int = 0
    request_count: int = 0
    error_code: str | None = None
    message: str
    collected_at: datetime | None = None
