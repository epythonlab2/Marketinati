"""OpenAPI contract tests for research output API routes."""

from types import SimpleNamespace

from backend.app.main import app


def test_research_output_routes_are_documented():
    paths = app.openapi()["paths"]
    expected = {
        "/api/v1/research-runs/{run_id}/findings",
        "/api/v1/findings/{finding_id}",
        "/api/v1/projects/{project_id}/research-runs/{run_id}/competitors",
        "/api/v1/projects/{project_id}/competitors",
        "/api/v1/competitors/{competitor_id}",
        "/api/v1/research-runs/{run_id}/reports",
        "/api/v1/reports/{report_id}",
    }
    assert expected.issubset(paths)


def test_finding_response_includes_evidence_ids():
    from backend.app.api.research_outputs import _finding_response
    from uuid import uuid4

    evidence_id = uuid4()
    now = __import__("datetime").datetime.now(__import__("datetime").UTC)
    record = SimpleNamespace(
        id=uuid4(),
        research_run_id=uuid4(),
        title="Customer problem",
        claim="Customers report delayed delivery.",
        classification="observation" if False else "fact",
        confidence="medium",
        support_status="supported",
        limitations=None,
        metadata_json={},
        evidence_items=[SimpleNamespace(id=evidence_id)],
        created_at=now,
        updated_at=now,
    )
    response = _finding_response(record)
    assert response.evidence_ids == [evidence_id]
