"""Validation tests for versioned research-run reproducibility snapshots."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from backend.app.main import app
from backend.app.schemas.reproducibility import ReproducibilitySnapshot
from backend.app.schemas.research_runs import ResearchRunResponse


def test_snapshot_records_known_inputs_and_allows_unknown_versions():
    captured_at = datetime(2026, 12, 30, 18, 0, tzinfo=UTC)
    snapshot = ReproducibilitySnapshot(
        schema_version=1,
        status="captured",
        captured_at=captured_at,
        workflow_version="1",
        query="Assess demand for reusable packaging",
        geography="Addis Ababa",
        ai_provider="ollama",
        ai_model="small-local-model",
        ai_settings={"temperature": 0.2, "max_tokens": 800},
    )

    assert snapshot.captured_at == captured_at
    assert snapshot.prompt_version is None
    assert snapshot.source_catalogue_version is None
    assert snapshot.ai_settings["temperature"] == 0.2


def test_legacy_snapshot_is_explicitly_unknown():
    snapshot = ReproducibilitySnapshot(
        schema_version=0,
        status="legacy_unknown",
    )

    assert snapshot.status == "legacy_unknown"
    assert snapshot.query is None


@pytest.mark.parametrize(
    "settings",
    [
        {"api_key": "not-allowed"},
        {"nested": {"authorization": "Bearer secret"}},
        {"credential": "not-allowed"},
        {"headers": {"Authorization": "Bearer abcdefghijklmnop"}},
        {"endpoint": "Bearer abcdefghijklmnop"},
        {"endpoint": "sk-12345678901234567890"},
        {"accessToken": "hidden"},
    ],
)
def test_snapshot_rejects_secret_bearing_settings(settings):
    with pytest.raises(ValidationError):
        ReproducibilitySnapshot(ai_settings=settings)


def test_snapshot_rejects_non_json_values_and_non_finite_numbers():
    with pytest.raises(ValidationError):
        ReproducibilitySnapshot(ai_settings={"temperature": float("nan")})

    with pytest.raises(ValidationError):
        ReproducibilitySnapshot(ai_settings={"object": object()})


def test_research_run_response_exposes_reproducibility_snapshot():
    assert "reproducibility_snapshot" in ResearchRunResponse.model_fields
    properties = app.openapi()["components"]["schemas"]["ResearchRunResponse"][
        "properties"
    ]
    assert "reproducibility_snapshot" in properties


def test_missing_response_snapshot_defaults_to_legacy_unknown():
    field = ResearchRunResponse.model_fields["reproducibility_snapshot"]
    snapshot = field.default_factory()
    assert snapshot.schema_version == 0
    assert snapshot.status == "legacy_unknown"
