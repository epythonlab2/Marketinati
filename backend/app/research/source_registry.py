"""Typed source registry metadata and deterministic eligibility evaluation.

This module validates source metadata only. It does not discover, retrieve, or
verify external content, and an eligible result is not retrieval authorization.
"""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Literal, Self
from urllib.parse import urlparse

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


SUPPORTED_SOURCE_CATEGORIES = {
    "website",
    "news",
    "government",
    "dataset",
    "social",
    "report",
    "other",
}

SUPPORTED_ACCESS_METHODS = {
    "manual",
    "public_download",
    "public_api",
    "user_upload",
}

SUPPORTED_UPDATE_CADENCES = {
    "real_time",
    "daily",
    "weekly",
    "monthly",
    "quarterly",
    "annual",
    "irregular",
    "unknown",
}


class SourceOrigin(StrEnum):
    """Identifies where source material originated."""

    PUBLIC = "public"
    USER_PROVIDED = "user_provided"


class PermissionStatus(StrEnum):
    """Explicit assessment of permitted use."""

    PERMITTED = "permitted"
    RESTRICTED = "restricted"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"


class EligibilityStatus(StrEnum):
    """Possible source eligibility outcomes."""

    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    NEEDS_REVIEW = "needs-review"


class WorldBankRetrievalApproval(BaseModel):
    """Explicit dataset-level approval for the fixed World Bank Indicators adapter."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    adapter_id: Literal["world_bank_indicators_v2"]
    approved: bool
    dataset_name: str = Field(min_length=1, max_length=200)
    dataset_source_id: int = Field(ge=1, strict=True)
    country_codes: list[str] = Field(min_length=1, max_length=50)
    indicator_codes: list[str] = Field(min_length=1, max_length=100)
    license_identifier: str = Field(min_length=1, max_length=120)
    license_url: str = Field(min_length=1, max_length=500)
    attribution: str = Field(min_length=1, max_length=500)
    verified_at: datetime

    @field_validator("country_codes")
    @classmethod
    def validate_country_codes(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip().upper() for value in values))
        if not cleaned or any(not re.fullmatch(r"[A-Z]{3}", value) for value in cleaned):
            raise ValueError("World Bank country codes must be ISO 3166-1 alpha-3 codes.")
        return cleaned

    @field_validator("indicator_codes")
    @classmethod
    def validate_indicator_codes(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(value.strip().upper() for value in values))
        pattern = r"[A-Z0-9]{1,12}(?:\.[A-Z0-9]{1,12}){0,8}"
        if not cleaned or any(not re.fullmatch(pattern, value) for value in cleaned):
            raise ValueError("World Bank indicator codes contain unsupported characters.")
        return cleaned

    @field_validator("license_url")
    @classmethod
    def validate_license_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("license_url must be an HTTPS URL.")
        return value

    @field_validator("verified_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("verified_at must include a timezone.")
        return value


class SourceRegistryMetadata(BaseModel):
    """Structured metadata required to register and assess a source."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    origin: SourceOrigin
    category: str
    publisher: str | None = None
    canonical_location: str | None = None
    access_method: str
    permission_status: PermissionStatus = PermissionStatus.UNKNOWN
    permitted_use_restrictions: list[str] = Field(default_factory=list)
    geographic_coverage: list[str] = Field(default_factory=list)
    language_coverage: list[str] = Field(default_factory=list)
    update_cadence: str = "unknown"
    last_verified_at: str | None = None
    freshness_notes: str | None = None
    reliability_notes: str | None = None
    limitations: list[str] = Field(default_factory=list)
    provenance_notes: str | None = None
    world_bank_approval: WorldBankRetrievalApproval | None = None

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        normalized = value.lower()
        if normalized not in SUPPORTED_SOURCE_CATEGORIES:
            raise ValueError(f"Unsupported source category: {value}")
        return normalized

    @field_validator("access_method")
    @classmethod
    def normalize_access_method(cls, value: str) -> str:
        return value.lower().replace("-", "_").replace(" ", "_")

    @field_validator("update_cadence")
    @classmethod
    def validate_update_cadence(cls, value: str) -> str:
        normalized = value.lower().replace("-", "_").replace(" ", "_")
        if normalized not in SUPPORTED_UPDATE_CADENCES:
            raise ValueError(f"Unsupported update cadence: {value}")
        return normalized

    @field_validator(
        "permitted_use_restrictions",
        "geographic_coverage",
        "language_coverage",
        "limitations",
    )
    @classmethod
    def clean_string_lists(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        return list(dict.fromkeys(cleaned))

    @model_validator(mode="after")
    def validate_origin_and_access_method(self) -> Self:
        if self.origin == SourceOrigin.USER_PROVIDED:
            if self.access_method != "user_upload":
                raise ValueError(
                    "User-provided material must use the user_upload access method."
                )
            if not self.provenance_notes:
                raise ValueError("User-provided material requires provenance notes.")
            if self.world_bank_approval is not None:
                raise ValueError("User-provided material cannot authorize public retrieval.")
        elif self.access_method == "user_upload":
            raise ValueError("Public sources cannot use the user_upload access method.")

        return self


class EligibilityContext(BaseModel):
    """Optional geographic and language requirements for evaluation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    required_geography: str | None = None
    required_language: str | None = None


class EligibilityReason(BaseModel):
    """Stable reason code and explanation for an eligibility decision."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str


class EligibilityResult(BaseModel):
    """Deterministic source eligibility outcome."""

    model_config = ConfigDict(extra="forbid")

    status: EligibilityStatus
    reasons: list[EligibilityReason] = Field(default_factory=list)


def _coverage_matches(required_value: str, coverage: list[str]) -> bool:
    """Check exact declared coverage, allowing explicit global coverage."""

    normalized_required = required_value.casefold()
    return any(
        item.casefold() in {"global", "worldwide", "all"}
        or item.casefold() == normalized_required
        for item in coverage
    )


def evaluate_source_eligibility(
    metadata: SourceRegistryMetadata,
    context: EligibilityContext | None = None,
) -> EligibilityResult:
    """Evaluate metadata without retrieving or independently verifying a source.

    Public sources require explicit permission and a supported access method.
    Unknown or ambiguous permission requires review. Explicit restrictions and
    unsupported access methods are ineligible.

    User-provided material is assessed only as material supplied by the user.
    It is not classified as a verified public source or authorized for retrieval.
    """

    reasons: list[EligibilityReason] = []
    context = context or EligibilityContext()

    if metadata.origin == SourceOrigin.USER_PROVIDED:
        reasons.append(
            EligibilityReason(
                code="user_provided_material",
                message=(
                    "Material was supplied by the user and is not independently "
                    "verified as a public source."
                ),
            )
        )
        return EligibilityResult(status=EligibilityStatus.ELIGIBLE, reasons=reasons)

    if metadata.access_method not in SUPPORTED_ACCESS_METHODS:
        reasons.append(
            EligibilityReason(
                code="unsupported_access_method",
                message=(
                    f"Access method '{metadata.access_method}' is not supported "
                    "by the registry."
                ),
            )
        )

    if metadata.permission_status == PermissionStatus.RESTRICTED:
        reasons.append(
            EligibilityReason(
                code="use_restricted",
                message="The source has explicitly restricted permitted use.",
            )
        )
    elif metadata.permission_status == PermissionStatus.UNKNOWN:
        reasons.append(
            EligibilityReason(
                code="permission_unknown",
                message="Permitted use has not been established.",
            )
        )
    elif metadata.permission_status == PermissionStatus.AMBIGUOUS:
        reasons.append(
            EligibilityReason(
                code="permission_ambiguous",
                message="The source's permitted-use conditions are ambiguous.",
            )
        )

    if metadata.permitted_use_restrictions:
        reasons.append(
            EligibilityReason(
                code="restrictions_require_review",
                message=(
                    "Declared permitted-use restrictions must be checked against "
                    "the intended activity before use."
                ),
            )
        )

    if not metadata.canonical_location:
        reasons.append(
            EligibilityReason(
                code="canonical_location_missing",
                message="The source has no recorded canonical location.",
            )
        )

    if not metadata.publisher:
        reasons.append(
            EligibilityReason(
                code="publisher_missing",
                message="The source publisher has not been identified.",
            )
        )

    if context.required_geography:
        if not metadata.geographic_coverage:
            reasons.append(
                EligibilityReason(
                    code="geographic_coverage_unknown",
                    message=(
                        "Geographic coverage is not recorded, so the required "
                        "geography cannot be confirmed."
                    ),
                )
            )
        elif not _coverage_matches(
            context.required_geography,
            metadata.geographic_coverage,
        ):
            reasons.append(
                EligibilityReason(
                    code="geographic_coverage_mismatch",
                    message=(
                        "The declared geographic coverage does not include "
                        f"'{context.required_geography}'."
                    ),
                )
            )

    if context.required_language:
        if not metadata.language_coverage:
            reasons.append(
                EligibilityReason(
                    code="language_coverage_unknown",
                    message=(
                        "Language coverage is not recorded, so the required "
                        "language cannot be confirmed."
                    ),
                )
            )
        elif not _coverage_matches(
            context.required_language,
            metadata.language_coverage,
        ):
            reasons.append(
                EligibilityReason(
                    code="language_coverage_mismatch",
                    message=(
                        "The declared language coverage does not include "
                        f"'{context.required_language}'."
                    ),
                )
            )

    ineligible_codes = {
        "unsupported_access_method",
        "use_restricted",
        "geographic_coverage_mismatch",
        "language_coverage_mismatch",
    }

    if any(reason.code in ineligible_codes for reason in reasons):
        status = EligibilityStatus.INELIGIBLE
    elif reasons:
        status = EligibilityStatus.NEEDS_REVIEW
    else:
        status = EligibilityStatus.ELIGIBLE

    return EligibilityResult(status=status, reasons=reasons)
