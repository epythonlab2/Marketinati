"""Contract and validation tests for source registry API exposure."""

import pytest
from pydantic import ValidationError

from backend.app.main import app
from backend.app.research.source_registry import SourceRegistryMetadata
from backend.app.schemas.sources import SourceCreate


def test_source_registry_routes_are_documented():
    paths = app.openapi()["paths"]
    assert "/api/v1/projects/{project_id}/sources" in paths
    assert "/api/v1/sources/{source_id}" in paths
    assert "/api/v1/research-runs/{run_id}/evidence" in paths
    assert "post" in paths["/api/v1/projects/{project_id}/sources"]
    assert "get" in paths["/api/v1/projects/{project_id}/sources"]


def test_public_source_metadata_requires_explicit_origin_and_access_method():
    payload = SourceCreate(
        title="Official statistics",
        registry={
            "origin": "public",
            "category": "government",
            "publisher": "Statistics Office",
            "canonical_location": "https://example.org/data",
            "access_method": "public_api",
            "permission_status": "permitted",
        },
    )
    assert payload.registry.origin.value == "public"


def test_user_provided_material_cannot_use_public_access_method():
    with pytest.raises(ValidationError):
        SourceRegistryMetadata(
            origin="user_provided",
            category="other",
            access_method="public_api",
            provenance_notes="Supplied by the user",
        )
