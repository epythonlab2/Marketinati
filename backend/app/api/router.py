"""Versioned API router."""

from fastapi import APIRouter

from backend.app.api.health import router as health_router
from backend.app.api.projects import router as projects_router
from backend.app.api.research_outputs import router as research_outputs_router
from backend.app.api.research_runs import router as research_runs_router
from backend.app.api.sources import router as sources_router
from backend.app.api.user_evidence import router as user_evidence_router
from backend.app.api.wikidata import router as wikidata_router
from backend.app.api.world_bank import router as world_bank_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(projects_router, tags=["projects"])
api_router.include_router(research_runs_router, tags=["research-runs"])
api_router.include_router(user_evidence_router, tags=["user-evidence"])
api_router.include_router(research_outputs_router, tags=["research-outputs"])
api_router.include_router(sources_router, tags=["sources"])
api_router.include_router(world_bank_router, tags=["world-bank"])
api_router.include_router(wikidata_router, tags=["wikidata"])
