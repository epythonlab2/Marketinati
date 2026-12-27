from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings with safe local development defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    marketly_env: str = "development"
    marketly_log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
