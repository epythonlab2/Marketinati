"""Tests for typed source registry metadata and eligibility rules."""

import pytest
from pydantic import ValidationError

from backend.app.research.source_registry import (
    EligibilityContext,
    EligibilityStatus,
    PermissionStatus,
    SourceOrigin,
    SourceRegistryMetadata,
    evaluate_source_eligibility,
)


def public_metadata(**overrides: object) -> SourceRegistryMetadata:
    values: dict[str, object] = {
        "origin": SourceOrigin.PUBLIC,
        "category": "government",
        "publisher": "Example Statistics Office",
        "canonical_location": "https://example.gov/data",
        "access_method": "public_download",
        "permission_status": PermissionStatus.PERMITTED,
        "geographic_coverage": ["Ethiopia"],
        "language_coverage": ["English"],
        "update_cadence": "monthly",
        "reliability_notes": "Official statistical publication.",
    }
    values.update(overrides)
    return SourceRegistryMetadata.model_validate(values)


def test_valid_public_source_is_eligible() -> None:
    result = evaluate_source_eligibility(
        public_metadata(),
        EligibilityContext(required_geography="Ethiopia", required_language="English"),
    )

    assert result.status == EligibilityStatus.ELIGIBLE
    assert result.reasons == []


@pytest.mark.parametrize(
    ("permission", "reason_code"),
    [
        (PermissionStatus.UNKNOWN, "permission_unknown"),
        (PermissionStatus.AMBIGUOUS, "permission_ambiguous"),
    ],
)
def test_unknown_or_ambiguous_permission_needs_review(
    permission: PermissionStatus,
    reason_code: str,
) -> None:
    result = evaluate_source_eligibility(
        public_metadata(permission_status=permission)
    )

    assert result.status == EligibilityStatus.NEEDS_REVIEW
    assert reason_code in {reason.code for reason in result.reasons}


def test_restricted_source_is_ineligible() -> None:
    result = evaluate_source_eligibility(
        public_metadata(permission_status=PermissionStatus.RESTRICTED)
    )

    assert result.status == EligibilityStatus.INELIGIBLE
    assert "use_restricted" in {reason.code for reason in result.reasons}


def test_unsupported_access_method_is_ineligible() -> None:
    result = evaluate_source_eligibility(public_metadata(access_method="browser_plugin"))

    assert result.status == EligibilityStatus.INELIGIBLE
    assert "unsupported_access_method" in {
        reason.code for reason in result.reasons
    }


def test_declared_use_restrictions_require_review() -> None:
    result = evaluate_source_eligibility(
        public_metadata(permitted_use_restrictions=["Non-commercial use only"])
    )

    assert result.status == EligibilityStatus.NEEDS_REVIEW
    assert "restrictions_require_review" in {
        reason.code for reason in result.reasons
    }


def test_missing_geographic_and_language_coverage_needs_review() -> None:
    result = evaluate_source_eligibility(
        public_metadata(geographic_coverage=[], language_coverage=[]),
        EligibilityContext(required_geography="Ethiopia", required_language="English"),
    )

    codes = {reason.code for reason in result.reasons}
    assert result.status == EligibilityStatus.NEEDS_REVIEW
    assert "geographic_coverage_unknown" in codes
    assert "language_coverage_unknown" in codes


def test_geographic_or_language_mismatch_is_ineligible() -> None:
    result = evaluate_source_eligibility(
        public_metadata(
            geographic_coverage=["Kenya"],
            language_coverage=["French"],
        ),
        EligibilityContext(required_geography="Ethiopia", required_language="English"),
    )

    codes = {reason.code for reason in result.reasons}
    assert result.status == EligibilityStatus.INELIGIBLE
    assert "geographic_coverage_mismatch" in codes
    assert "language_coverage_mismatch" in codes


def test_missing_publisher_and_canonical_location_need_review() -> None:
    result = evaluate_source_eligibility(
        public_metadata(publisher=None, canonical_location=None)
    )

    codes = {reason.code for reason in result.reasons}
    assert result.status == EligibilityStatus.NEEDS_REVIEW
    assert "publisher_missing" in codes
    assert "canonical_location_missing" in codes


def test_user_provided_material_is_not_a_verified_public_source() -> None:
    metadata = SourceRegistryMetadata(
        origin=SourceOrigin.USER_PROVIDED,
        category="report",
        access_method="user_upload",
        provenance_notes="Uploaded by the user for this research project.",
    )

    result = evaluate_source_eligibility(metadata)

    assert result.status == EligibilityStatus.ELIGIBLE
    assert result.reasons[0].code == "user_provided_material"
    assert "not independently verified" in result.reasons[0].message


def test_user_provided_material_requires_provenance_and_upload_method() -> None:
    with pytest.raises(ValidationError, match="provenance notes"):
        SourceRegistryMetadata(
            origin=SourceOrigin.USER_PROVIDED,
            category="report",
            access_method="user_upload",
        )

    with pytest.raises(ValidationError, match="user_upload"):
        SourceRegistryMetadata(
            origin=SourceOrigin.USER_PROVIDED,
            category="report",
            access_method="public_download",
            provenance_notes="User supplied.",
        )


def test_metadata_normalizes_values_and_serializes_as_json() -> None:
    metadata = public_metadata(
        category="GOVERNMENT",
        access_method="public-download",
        update_cadence="monthly",
        geographic_coverage=[" Ethiopia ", "Ethiopia"],
    )

    dumped = metadata.model_dump(mode="json")

    assert metadata.category == "government"
    assert metadata.access_method == "public_download"
    assert metadata.geographic_coverage == ["Ethiopia"]
    assert dumped["origin"] == "public"
    assert dumped["permission_status"] == "permitted"


def test_unknown_category_and_cadence_are_rejected() -> None:
    with pytest.raises(ValidationError, match="Unsupported source category"):
        public_metadata(category="unknown")

    with pytest.raises(ValidationError, match="Unsupported update cadence"):
        public_metadata(update_cadence="every few days")


def test_eligibility_evaluation_is_deterministic() -> None:
    metadata = public_metadata(permission_status=PermissionStatus.UNKNOWN)

    first = evaluate_source_eligibility(metadata)
    second = evaluate_source_eligibility(metadata)

    assert first.model_dump(mode="json") == second.model_dump(mode="json")
