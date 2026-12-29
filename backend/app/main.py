from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.app.api.router import api_router
from backend.app.core.config import get_settings
from backend.app.core.database import dispose_database_engine, get_engine
from backend.app.core.errors import register_exception_handlers


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize configured database resources and always dispose them on shutdown."""
    try:
        if get_settings().database_url is not None:
            get_engine()
        yield
    finally:
        await dispose_database_engine()


settings = get_settings()

app = FastAPI(
    title="Marketinati API",
    version="0.1.0",
    description="Local-first API for evidence-based market research.",
    debug=settings.env == "development",
    lifespan=lifespan,
)
register_exception_handlers(app)
app.include_router(api_router, prefix="/api/v1")


@app.get("/health", tags=["health"])
async def health_check() -> dict[str, str]:
    """Return process-level health without checking external services or secrets."""
    return {"status": "ok", "service": "marketinati-api"}
