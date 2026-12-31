"""API tests for project and research-run endpoints."""

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.api import projects as projects_api
from backend.app.api import research_runs as runs_api
from backend.app.core.config import Settings
from backend.app.core.database import get_db_session
from backend.app.main import app


class Transaction:
    """Minimal async transaction context for endpoint unit tests."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None


class FakeSession:
    """Session stub used when repository calls are mocked."""

    def begin(self):
        return Transaction()


async def override_session():
    yield FakeSession()


@pytest.fixture(autouse=True)
def disable_database_lifespan(monkeypatch):
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: SimpleNamespace(database_url=None),
    )


def project_record():
    now = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)
    return SimpleNamespace(
        id=uuid4(),
        name="Reusable packaging",
        description=None,
        industry="Packaging",
        geography="Addis Ababa",
        status="active",
        settings={},
        created_at=now,
        updated_at=now,
    )


def run_record(project_id):
    now = datetime(2026, 12, 30, 7, 0, tzinfo=UTC)
    return SimpleNamespace(
        id=uuid4(),
        project_id=project_id,
        run_number=1,
        status="queued",
        idempotency_key="request-001",
        query="Assess local demand",
        stage="queued",
        progress={"completed": 0, "total": None},
        retry_count=0,
        max_retries=3,
        timeout_at=now,
        last_retry_at=None,
        cancel_requested_at=None,
        failure_reason=None,
        geography="Addis Ababa",
        started_at=None,
        completed_at=None,
        error_message=None,
        ai_provider="ollama",
        ai_model="local-model",
        ai_model_version=None,
        ai_settings={},
        recovery_metadata={},
        created_at=now,
        updated_at=now,
    )


def test_project_create_endpoint_returns_created_project(monkeypatch) -> None:
    project = project_record()
    create = AsyncMock(return_value=project)
    monkeypatch.setattr(projects_api, "create_project", create)
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/projects",
                json={"name": "Reusable packaging", "industry": "Packaging"},
            )
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 201
    assert response.json()["id"] == str(project.id)
    assert response.json()["name"] == project.name
    create.assert_awaited_once()


def test_project_create_rejects_whitespace_only_name() -> None:
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post("/api/v1/projects", json={"name": "   "})
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_project_get_endpoint_returns_not_found(monkeypatch) -> None:
    monkeypatch.setattr(projects_api, "get_project", AsyncMock(return_value=None))
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.get(f"/api/v1/projects/{uuid4()}")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "project_not_found"


def test_research_run_create_endpoint_preserves_project_association(monkeypatch) -> None:
    project = project_record()
    run = run_record(project.id)
    create = AsyncMock(return_value=(run, True))
    monkeypatch.setattr(runs_api, "get_project", AsyncMock(return_value=project))
    monkeypatch.setattr(
        runs_api,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            AI_PROVIDER="ollama",
            AI_MODEL="local-model",
            AI_API_KEY="never-persist-this",
        ),
    )
    monkeypatch.setattr(runs_api, "create_or_get_active_research_run", create)
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/projects/{project.id}/research-runs",
                json={
                    "query": "Assess local demand",
                    "idempotency_key": "request-001",
                    "geography": "Addis Ababa",
                },
            )
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 201
    assert response.json()["project_id"] == str(project.id)
    assert response.json()["run_number"] == 1
    create.assert_awaited_once()
    assert create.await_args.kwargs["idempotency_key"] == "request-001"
    assert create.await_args.kwargs["ai_provider"] == "ollama"
    assert create.await_args.kwargs["ai_model"] == "local-model"
    assert create.await_args.kwargs["ai_settings"]["context_size"] == 4096
    assert "api_key" not in create.await_args.kwargs["ai_settings"]
    assert "never-persist-this" not in repr(create.await_args.kwargs["ai_settings"])


def test_research_run_create_returns_not_found_for_missing_project(monkeypatch) -> None:
    create = AsyncMock()
    monkeypatch.setattr(runs_api, "get_project", AsyncMock(return_value=None))
    monkeypatch.setattr(runs_api, "create_or_get_active_research_run", create)
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/projects/{uuid4()}/research-runs",
                json={"query": "Assess local demand"},
            )
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "project_not_found"
    create.assert_not_awaited()


def test_terminal_research_run_cannot_be_cancelled(monkeypatch) -> None:
    run = run_record(uuid4())
    run.status = "completed"
    monkeypatch.setattr(
        runs_api,
        "get_research_run",
        AsyncMock(return_value=run),
    )
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(f"/api/v1/research-runs/{run.id}/cancel")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_research_run_transition"


def test_project_and_research_run_routes_are_documented() -> None:
    schema = app.openapi()
    paths = schema["paths"]

    assert "/api/v1/projects" in paths
    assert "/api/v1/projects/{project_id}" in paths
    assert "/api/v1/projects/{project_id}/research-runs" in paths
    assert "/api/v1/projects/{project_id}/research-runs/active" in paths
    assert "/api/v1/research-runs/{run_id}" in paths
    assert "/api/v1/research-runs/{run_id}/cancel" in paths
    assert "/api/v1/research-runs/{run_id}/retry" in paths


def test_repeated_research_run_request_returns_success_not_created(monkeypatch) -> None:
    project = project_record()
    run = run_record(project.id)
    monkeypatch.setattr(runs_api, "get_project", AsyncMock(return_value=project))
    monkeypatch.setattr(
        runs_api,
        "create_or_get_active_research_run",
        AsyncMock(return_value=(run, False)),
    )
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(
                f"/api/v1/projects/{project.id}/research-runs",
                json={"query": "Assess local demand", "idempotency_key": "request-001"},
            )
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 200
    assert response.json()["id"] == str(run.id)


def test_queued_research_run_cannot_be_retried(monkeypatch) -> None:
    run = run_record(uuid4())
    monkeypatch.setattr(runs_api, "get_research_run", AsyncMock(return_value=run))
    app.dependency_overrides[get_db_session] = override_session

    try:
        with TestClient(app) as client:
            response = client.post(f"/api/v1/research-runs/{run.id}/retry")
    finally:
        app.dependency_overrides.pop(get_db_session, None)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "invalid_research_run_transition"
