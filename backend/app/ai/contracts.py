"""Typed, provider-neutral request and response contracts for AI generation."""

import json
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GenerationRequest(BaseModel):
    """A bounded text-generation request independent of provider APIs."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    system_prompt: str | None = Field(default=None, max_length=20_000)
    user_prompt: str = Field(min_length=1, max_length=100_000)
    output_schema: dict[str, Any] | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    max_tokens: int = Field(default=2_048, ge=1, le=8_192)

    @field_validator("system_prompt", "user_prompt")
    @classmethod
    def reject_blank_prompts(cls, value: str | None) -> str | None:
        """Reject whitespace-only prompt values without rewriting user content."""
        if value is not None and not value.strip():
            raise ValueError("Prompt content must not be blank.")
        return value

    @field_validator("output_schema")
    @classmethod
    def validate_output_schema(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        """Require a bounded JSON-compatible schema object before provider dispatch."""
        if value is None:
            return None
        try:
            encoded = json.dumps(value, allow_nan=False, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError("Output schema must contain JSON-compatible values.") from exc
        if len(encoded.encode("utf-8")) > 32_768:
            raise ValueError("Output schema must not exceed 32 KiB.")
        return value


class GenerationUsage(BaseModel):
    """Optional token accounting normalized across provider implementations."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)


class GenerationResponse(BaseModel):
    """Normalized generation result returned by any provider adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    text: str
    provider: str = Field(min_length=1, max_length=64)
    model: str = Field(min_length=1, max_length=128)
    finish_reason: str | None = Field(default=None, max_length=64)
    usage: GenerationUsage | None = None
