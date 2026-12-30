"""Health and dependency-readiness endpoints."""

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from backend.app.core.database import get_engine
from backend.app.core.errors import AppError

router = APIRouter()


@router.get("/health/ready")
async def readiness_check() -> dict[str, str]:
    """Check database readiness separately from process health."""
    try:
        engine = get_engine()
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (RuntimeError, SQLAlchemyError) as exc:
        raise AppError(
            status_code=503,
            code="database_unavailable",
            message="The database is not ready.",
        ) from exc

    return {
        "status": "ready",
        "service": "marketinati-api",
        "database": "ok",
    }
