from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings with safe local development defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        env_prefix="MARKETINATI_",
    )

    env: str = "development"
    log_level: str = "INFO"
    database_url: str | None = Field(default=None, validation_alias="DATABASE_URL")

    ai_provider: str = Field(
        default="ollama", min_length=1, max_length=40, validation_alias="AI_PROVIDER"
    )
    ai_model: str | None = Field(default=None, validation_alias="AI_MODEL")
    ai_base_url: str = Field(
        default="http://127.0.0.1:11434", validation_alias="AI_BASE_URL"
    )
    ai_api_key: SecretStr | None = Field(
        default=None,
        validation_alias="AI_API_KEY",
        repr=False,
        exclude=True,
    )
    ai_timeout: float = Field(
        default=60.0, ge=1.0, le=300.0, validation_alias="AI_TIMEOUT"
    )
    ai_max_retries: int = Field(
        default=2, ge=0, le=5, validation_alias="AI_MAX_RETRIES"
    )
    ai_context_size: int = Field(
        default=4096, ge=256, le=8192, validation_alias="AI_CONTEXT_SIZE"
    )
    ai_temperature: float = Field(
        default=0.2, ge=0.0, le=2.0, validation_alias="AI_TEMPERATURE"
    )

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, value: str | None) -> str | None:
        """Require the async PostgreSQL driver when a database URL is configured."""
        if value is not None and not value.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme.")
        return value

    @field_validator("ai_provider")
    @classmethod
    def validate_ai_provider(cls, value: str) -> str:
        """Normalize provider identifiers to a conservative lowercase slug."""
        normalized = value.strip().lower()
        identifier = normalized.replace("-", "").replace("_", "")
        if not identifier or not identifier.isalnum():
            raise ValueError("AI_PROVIDER must be a non-empty provider identifier.")
        return normalized

    @field_validator("ai_model")
    @classmethod
    def normalize_ai_model(cls, value: str | None) -> str | None:
        """Normalize an optional model identifier without selecting a default model."""
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            return None
        if len(normalized) > 128:
            raise ValueError("AI_MODEL must not exceed 128 characters.")
        return normalized

    @field_validator("ai_base_url")
    @classmethod
    def validate_ai_base_url(cls, value: str) -> str:
        """Accept HTTP(S) endpoints without embedded credentials or URL fragments."""
        normalized = value.strip()
        parsed = urlsplit(normalized)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "AI_BASE_URL must be an HTTP(S) URL without credentials or query data."
            )
        return normalized.rstrip("/")


@lru_cache
def get_settings() -> Settings:
    return Settings()
