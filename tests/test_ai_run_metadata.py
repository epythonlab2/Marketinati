import asyncio
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import Response
from pydantic import ValidationError

from backend.app.ai.factory import build_ai_run_metadata
from backend.app.api import research_runs
from backend.app.core.config import Settings
from backend.app.schemas.research_runs import ResearchRunCreate


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        AI_PROVIDER="ollama",
        AI_MODEL="approved-local-tag",
        AI_BASE_URL="http://127.0.0.1:11434",
        AI_API_KEY="must-not-be-recorded",
        AI_TIMEOUT=45,
        AI_MAX_RETRIES=2,
        AI_CONTEXT_SIZE=4096,
        AI_TEMPERATURE=0.3,
    )


def test_ai_run_metadata_contains_only_nonsecret_runtime_settings() -> None:
    metadata = build_ai_run_metadata(_settings())

    assert metadata == {
        "ai_provider": "ollama",
        "ai_model": "approved-local-tag",
        "ai_model_version": None,
        "ai_settings": {
            "context_size": 4096,
            "timeout_seconds": 45,
            "max_retries": 2,
            "temperature": 0.3,
        },
    }
    assert "must-not-be-recorded" not in repr(metadata)
    assert "api_key" not in repr(metadata)
    assert "base_url" not in metadata["ai_settings"]


def test_research_run_request_rejects_client_supplied_ai_metadata() -> None:
    with pytest.raises(ValidationError):
        ResearchRunCreate(
            query="Assess local demand",
            ai_provider="untrusted-provider",
            ai_model="unapproved-model",
            ai_settings={"api_key": "secret"},
        )


def test_research_run_endpoint_snapshots_server_ai_settings(monkeypatch) -> None:
    settings = _settings()
    run = object()
    get_project = AsyncMock(return_value=object())
    create_run = AsyncMock(return_value=(run, True))
    monkeypatch.setattr(research_runs, "get_settings", lambda: settings)
    monkeypatch.setattr(research_runs, "get_project", get_project)
    monkeypatch.setattr(research_runs, "create_or_get_active_research_run", create_run)
    monkeypatch.setattr(
        research_runs.ResearchRunResponse,
        "model_validate",
        lambda value: value,
    )

    class Transaction:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

    class Session:
        def begin(self):
            return Transaction()

    response = Response()
    result = asyncio.run(
        research_runs.create_research_run_endpoint(
            uuid4(),
            ResearchRunCreate(query="Assess local demand"),
            Session(),
            response,
        )
    )

    kwargs = create_run.await_args.kwargs
    assert result is run
    assert response.status_code == 201
    assert kwargs["ai_provider"] == "ollama"
    assert kwargs["ai_model"] == "approved-local-tag"
    assert kwargs["ai_model_version"] is None
    assert kwargs["ai_settings"]["context_size"] == 4096
    assert "api_key" not in kwargs["ai_settings"]
    assert "must-not-be-recorded" not in repr(kwargs["ai_settings"])
