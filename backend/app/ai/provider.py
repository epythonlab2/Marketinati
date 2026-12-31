"""Provider protocol and safe, normalized provider failures."""

from enum import StrEnum
from typing import Protocol, runtime_checkable

from backend.app.ai.contracts import GenerationRequest, GenerationResponse


class AIErrorCategory(StrEnum):
    """Stable error categories that do not expose provider-specific details."""

    UNAVAILABLE = "unavailable"
    TIMEOUT = "timeout"
    RATE_LIMITED = "rate_limited"
    AUTHENTICATION = "authentication"
    INVALID_REQUEST = "invalid_request"
    PROVIDER_ERROR = "provider_error"


class AIProviderError(Exception):
    """A sanitized provider failure suitable for application-level handling."""

    def __init__(self, category: AIErrorCategory) -> None:
        self.category = category
        super().__init__(f"AI provider request failed: {category.value}.")


@runtime_checkable
class AIProvider(Protocol):
    """Async contract implemented by local or hosted model providers."""

    async def generate(
        self,
        request: GenerationRequest,
        *,
        timeout: float,
    ) -> GenerationResponse:
        """Generate text within the caller-supplied timeout and normalize the result."""
