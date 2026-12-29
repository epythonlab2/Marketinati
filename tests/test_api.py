from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.api import health
from backend.app.core.errors import AppError, register_exception_handlers
from backend.app.main import app


def test_configured_database_is_initialized_and_disposed(
    monkeypatch,
) -> None:
    create_engine = Mock(return_value=object())
    monkeypatch.setattr("backend.app.main.get_engine", create_engine)

    class SessionTransaction:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *_):
            return None

    session_factory = SimpleNamespace(begin=lambda: SessionTransaction())
    monkeypatch.setattr("backend.app.main.get_session_factory", lambda: session_factory)
    recover = AsyncMock(return_value=2)
    monkeypatch.setattr("backend.app.main.recover_interrupted_research_runs", recover)

    dispose = AsyncMock()
    monkeypatch.setattr("backend.app.main.dispose_database_engine", dispose)
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: SimpleNamespace(database_url="postgresql+asyncpg://local/db"),
    )

    with TestClient(app):
        pass

    dispose.assert_awaited_once()
    create_engine.assert_called_once()
    recover.assert_awaited_once()


def test_missing_database_does_not_prevent_process_startup(monkeypatch) -> None:
    create_engine = Mock()
    dispose = AsyncMock()
    monkeypatch.setattr("backend.app.main.get_engine", create_engine)
    monkeypatch.setattr("backend.app.main.dispose_database_engine", dispose)
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: SimpleNamespace(database_url=None),
    )

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    create_engine.assert_not_called()
    dispose.assert_awaited_once()


def test_readiness_returns_success_when_database_is_available(monkeypatch) -> None:
    class Connection:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def execute(self, statement):
            assert str(statement) == "SELECT 1"

    class Engine:
        def connect(self):
            return Connection()

    monkeypatch.setattr(health, "get_engine", lambda: Engine())

    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "service": "marketinati-api",
        "database": "ok",
    }


def test_readiness_hides_database_connection_details(monkeypatch) -> None:
    def unavailable_engine():
        raise RuntimeError(
            "postgresql+asyncpg://user:secret@private-host/internal"
        )

    monkeypatch.setattr(health, "get_engine", unavailable_engine)

    with TestClient(app) as client:
        response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "error": {
            "code": "database_unavailable",
            "message": "The database is not ready.",
        }
    }
    assert "secret" not in response.text
    assert "private-host" not in response.text


def test_application_and_validation_errors_use_consistent_shape() -> None:
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/expected-error")
    async def expected_error():
        raise AppError(409, "conflict", "The request conflicts with current state.")

    @test_app.get("/validated")
    async def validated(value: int):
        return {"value": value}

    with TestClient(test_app) as client:
        app_error = client.get("/expected-error")
        validation_error = client.get("/validated", params={"value": "not-an-int"})

    assert app_error.status_code == 409
    assert app_error.json() == {
        "error": {
            "code": "conflict",
            "message": "The request conflicts with current state.",
        }
    }
    assert validation_error.status_code == 422
    assert validation_error.json()["error"]["code"] == "validation_error"
    assert validation_error.json()["error"]["message"] == "Request validation failed."
    assert "input" not in validation_error.json()["error"]["details"][0]
