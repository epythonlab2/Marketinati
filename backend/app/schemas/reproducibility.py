"""Versioned, secret-free research-run reproducibility metadata."""

from datetime import datetime
import math
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_SECRET_KEY = re.compile(
    r"(^|[_-])(api[_-]?key|access[_-]?token|refresh[_-]?token|secret|password|"
    r"credential|authorization|private[_-]?key)([_-]|$)",
    re.IGNORECASE,
)
_SECRET_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}")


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
            if _SECRET_KEY.search(key):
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
