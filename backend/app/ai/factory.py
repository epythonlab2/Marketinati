"""Lazy provider construction from validated application settings."""

from functools import lru_cache
from typing import Any

from backend.app.ai.ollama import OllamaProvider
from backend.app.ai.provider import AIErrorCategory, AIProvider, AIProviderError
from backend.app.core.config import Settings


@lru_cache(maxsize=8)
def _cached_provider(
    provider_name: str,
    base_url: str,
    model: str | None,
    temperature: float,
    context_size: int,
) -> AIProvider:
    """Reuse one provider instance per configuration to serialize local inference."""
    if provider_name == "ollama":
        try:
            return OllamaProvider(
                base_url=base_url,
                model=model,
                temperature=temperature,
                context_size=context_size,
            )
        except ValueError:
            raise AIProviderError(AIErrorCategory.INVALID_REQUEST) from None
    raise AIProviderError(AIErrorCategory.INVALID_REQUEST)


def create_ai_provider(settings: Settings) -> AIProvider:
    """Construct a provider without checking service availability or downloading models."""
    return _cached_provider(
        settings.ai_provider,
        settings.ai_base_url,
        settings.ai_model,
        settings.ai_temperature,
        settings.ai_context_size,
    )


def build_ai_run_metadata(settings: Settings) -> dict[str, Any]:
    """Return a secret-free provider configuration snapshot for a research run."""
    return {
        "ai_provider": settings.ai_provider,
        "ai_model": settings.ai_model,
        "ai_model_version": None,
        "ai_settings": {
            "context_size": settings.ai_context_size,
            "timeout_seconds": settings.ai_timeout,
            "max_retries": settings.ai_max_retries,
            "temperature": settings.ai_temperature,
        },
    }
