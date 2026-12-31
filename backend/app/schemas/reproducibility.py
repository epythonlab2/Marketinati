"""Versioned, secret-free research-run reproducibility metadata."""

import math
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_SECRET_VALUE = re.compile(
    r"(?i)(\bBearer\s+[A-Za-z0-9._~+/=-]{8,}|\bsk-[A-Za-z0-9_-]{16,}|"
    r"\bgh[pousr]_[A-Za-z0-9]{20,}|\bAIza[A-Za-z0-9_-]{30,}|"
    r"\bAKIA[0-9A-Z]{16}|\bxox[baprs]-[A-Za-z0-9-]{10,})"
)


def _is_secret_key(key: str) -> bool:
    normalized = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()
    parts = set(filter(None, re.split(r"[^a-z0-9]+", normalized)))
    return (
        bool(
            parts
            & {
                "token",
                "secret",
                "password",
                "credential",
                "authorization",
                "auth",
                "key",
            }
        )
        or ("api" in parts and "key" in parts)
        or ("private" in parts and "key" in parts)
    )


def _validate_safe_json(value: Any, path: str = "ai_settings") -> None:
    """Reject secret-like keys and values that cannot be stored as JSON."""
    if value is None or isinstance(value, (str, bool, int)):
        if isinstance(value, str) and _SECRET_VALUE.search(value):
            raise ValueError(f"{path} contains a credential-like value.")
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must contain finite numbers.")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_safe_json(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} keys must be strings.")
            if _is_secret_key(key):
                raise ValueError(f"{path}.{key} is not permitted in reproducibility metadata.")
            _validate_safe_json(item, f"{path}.{key}")
        return
    raise ValueError(f"{path} must contain JSON-compatible values only.")


class ReproducibilitySnapshot(BaseModel):
    """Known non-secret inputs and version identifiers for one research run."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[0, 1] = 1
    status: Literal["captured", "legacy_unknown"] = "captured"
    captured_at: datetime | None = None
    application_version: str | None = None
    workflow_version: str | None = None
    prompt_version: str | None = None
    source_catalogue_version: str | None = None
    query: str | None = None
    geography: str | None = None
    ai_provider: str | None = None
    ai_model: str | None = None
    ai_model_version: str | None = None
    ai_settings: dict[str, Any] = Field(default_factory=dict)

    @field_validator("ai_settings")
    @classmethod
    def validate_ai_settings(cls, value: dict[str, Any]) -> dict[str, Any]:
        _validate_safe_json(value)
        return value
