"""Versioned API router."""

from fastapi import APIRouter

from backend.app.api.health import router as health_router
from backend.app.api.projects import router as projects_router
from backend.app.api.research_runs import router as research_runs_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(projects_router, tags=["projects"])
api_router.include_router(research_runs_router, tags=["research-runs"])
