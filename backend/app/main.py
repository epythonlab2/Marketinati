from fastapi import FastAPI

from backend.app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title="Marketly API",
    version="0.1.0",
    description="Local-first API for evidence-based market research.",
    debug=settings.marketly_env == "development",
)


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Return process-level health without checking external services or secrets."""
    return {"status": "ok", "service": "marketly-api"}
