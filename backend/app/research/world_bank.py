"""Bounded, policy-gated adapter for World Bank Indicators API v2."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from math import isfinite
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from backend.app.models import Source
from backend.app.research.source_registry import (
    EligibilityStatus,
    PermissionStatus,
    SourceOrigin,
    SourceRegistryMetadata,
    evaluate_source_eligibility,
)

WORLD_BANK_API_ROOT = "https://api.worldbank.org/v2"
MAX_RESPONSE_BYTES = 2_000_000
MAX_PAGES = 5
PER_PAGE = 100
MAX_ATTEMPTS = 2
REQUEST_TIMEOUT_SECONDS = 10.0
_RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


class WorldBankRetrievalError(Exception):
    """A safe, classified retrieval failure."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int | None = None,
        request_count: int = 0,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.request_count = request_count


@dataclass(frozen=True, slots=True)
class WorldBankRequest:
    """Validated query for one approved country and indicator."""

    country_code: str
    indicator_code: str
    start_year: int
    end_year: int

    def __post_init__(self) -> None:
        country = self.country_code.upper()
        indicator = self.indicator_code.upper()
        if not re.fullmatch(r"[A-Z]{3}", country):
            raise ValueError("country_code must be a three-letter ISO country code.")
        pattern = r"[A-Z0-9]{1,12}(?:\.[A-Z0-9]{1,12}){0,8}"
        if not re.fullmatch(pattern, indicator):
            raise ValueError("indicator_code contains unsupported characters.")
        current_year = datetime.now(UTC).year
        if (
            isinstance(self.start_year, bool)
            or isinstance(self.end_year, bool)
            or not isinstance(self.start_year, int)
            or not isinstance(self.end_year, int)
            or not 1 <= self.start_year <= self.end_year <= current_year
        ):
            raise ValueError("Years must be an ordered range from year 1 through the current year.")
        object.__setattr__(self, "country_code", country)
        object.__setattr__(self, "indicator_code", indicator)


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True, slots=True)
class WorldBankCollection:
    observations: tuple[dict[str, Any], ...]
    request_url: str
    collected_at: datetime
    pages_read: int
    request_count: int
    total_records: int
    outcome: str


class AsyncHttpTransport(Protocol):
    async def get(self, url: str, *, timeout: float, max_bytes: int) -> HttpResponse:
        """Fetch one URL under strict timeout and response-size limits."""


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibTransport:
    """Standard-library HTTPS transport that refuses redirects and caps bytes."""

    async def get(self, url: str, *, timeout: float, max_bytes: int) -> HttpResponse:
        return await asyncio.to_thread(self._get_sync, url, timeout, max_bytes)

    @staticmethod
    def _get_sync(url: str, timeout: float, max_bytes: int) -> HttpResponse:
        parsed = urlparse(url)
        if parsed.scheme != "https" or parsed.hostname != "api.worldbank.org":
            raise WorldBankRetrievalError(
                "unsafe_destination", "Request destination is not allowed."
            )
        request = Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "Marketinati/0.1"},
        )
        opener = build_opener(_NoRedirectHandler)
        try:
            with opener.open(request, timeout=timeout) as response:
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise WorldBankRetrievalError(
                        "response_too_large",
                        "World Bank response exceeded the size limit.",
                    )
                return HttpResponse(
                    response.status,
                    {key.lower(): value for key, value in response.headers.items()},
                    body,
                )
        except HTTPError as exc:
            if exc.code in {301, 302, 303, 307, 308}:
                raise WorldBankRetrievalError(
                    "redirect_rejected",
                    "World Bank API redirects are not followed.",
                    http_status=exc.code,
                ) from exc
            body = exc.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise WorldBankRetrievalError(
                    "response_too_large", "World Bank error response exceeded the size limit."
                ) from exc
            return HttpResponse(
                exc.code,
                {key.lower(): value for key, value in exc.headers.items()},
                body,
            )
        except URLError as exc:
            raise WorldBankRetrievalError(
                "network_unavailable", "World Bank API request failed."
            ) from exc


def _approval_for(source: Source) -> dict[str, Any]:
    """Require explicit source, terms, and dataset-level approval before any I/O."""
    if source.source_origin != SourceOrigin.PUBLIC.value or source.terms_reviewed is not True:
        raise WorldBankRetrievalError(
            "source_not_approved", "Source is not approved for public retrieval."
        )
    registry_data = (source.metadata_json or {}).get("registry")
    if not isinstance(registry_data, dict):
        raise WorldBankRetrievalError("source_not_approved", "Source registry metadata is missing.")
    try:
        registry = SourceRegistryMetadata.model_validate(registry_data)
    except Exception as exc:
        raise WorldBankRetrievalError(
            "source_not_approved", "Source registry metadata is invalid."
        ) from exc
    if (
        registry.origin != SourceOrigin.PUBLIC
        or registry.access_method != "public_api"
        or registry.permission_status != PermissionStatus.PERMITTED
        or (registry.publisher or "").casefold() != "world bank"
        or (registry.canonical_location or "").rstrip("/") != WORLD_BANK_API_ROOT
        or (source.canonical_url or "").rstrip("/") != WORLD_BANK_API_ROOT
        or (source.publisher or "").casefold() != "world bank"
    ):
        raise WorldBankRetrievalError(
            "source_not_approved", "Source does not match the World Bank API policy."
        )
    if evaluate_source_eligibility(registry).status != EligibilityStatus.ELIGIBLE:
        raise WorldBankRetrievalError("source_not_eligible", "Source eligibility requires review.")
    approval = registry.world_bank_approval
    if approval is None or not approval.approved:
        raise WorldBankRetrievalError(
            "dataset_not_approved", "Dataset-level retrieval approval is missing."
        )
    return approval.model_dump(mode="json")


def _build_url(request: WorldBankRequest, page: int, dataset_source_id: int) -> str:
    if not 1 <= page <= MAX_PAGES:
        raise ValueError("page exceeds the configured World Bank pagination limit.")
    if (
        isinstance(dataset_source_id, bool)
        or not isinstance(dataset_source_id, int)
        or dataset_source_id < 1
    ):
        raise ValueError("dataset_source_id must be a positive integer.")
    path = (
        f"{WORLD_BANK_API_ROOT}/country/{request.country_code}/indicator/{request.indicator_code}"
    )
    query = urlencode(
        {
            "format": "json",
            "date": f"{request.start_year}:{request.end_year}",
            "per_page": str(PER_PAGE),
            "page": str(page),
            "source": str(dataset_source_id),
        }
    )
    return f"{path}?{query}"


def _parse_page(body: bytes) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WorldBankRetrievalError(
            "malformed_json", "World Bank returned malformed JSON."
        ) from exc
    if (
        not isinstance(payload, list)
        or len(payload) != 2
        or not isinstance(payload[0], dict)
        or not isinstance(payload[1], (list, type(None)))
    ):
        raise WorldBankRetrievalError(
            "malformed_payload", "World Bank response has an unexpected structure."
        )
    metadata = payload[0]
    if not all(
        isinstance(metadata.get(key), int) and not isinstance(metadata.get(key), bool)
        for key in ("page", "pages", "per_page", "total")
    ):
        raise WorldBankRetrievalError(
            "malformed_metadata", "World Bank pagination metadata is invalid."
        )
    observations = payload[1] or []
    if not all(isinstance(item, dict) for item in observations):
        raise WorldBankRetrievalError(
            "malformed_observations", "World Bank observations are invalid."
        )
    return metadata, observations


class WorldBankIndicatorsAdapter:
    """Collect only explicitly approved World Bank indicator observations."""

    def __init__(
        self,
        transport: AsyncHttpTransport | None = None,
        *,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
        max_response_bytes: int = MAX_RESPONSE_BYTES,
        max_pages: int = MAX_PAGES,
        max_attempts: int = MAX_ATTEMPTS,
    ) -> None:
        if not 0 < timeout <= 30:
            raise ValueError("timeout must be greater than 0 and no more than 30 seconds.")
        if not 1 <= max_response_bytes <= MAX_RESPONSE_BYTES:
            raise ValueError("max_response_bytes exceeds the configured safety limit.")
        if not 1 <= max_pages <= MAX_PAGES:
            raise ValueError("max_pages exceeds the configured safety limit.")
        if not 1 <= max_attempts <= MAX_ATTEMPTS:
            raise ValueError("max_attempts exceeds the configured safety limit.")
        self.transport = transport or UrllibTransport()
        self.timeout = timeout
        self.max_response_bytes = max_response_bytes
        self.max_pages = max_pages
        self.max_attempts = max_attempts

    async def collect(self, source: Source, request: WorldBankRequest) -> WorldBankCollection:
        approval = _approval_for(source)
        if request.country_code not in approval["country_codes"]:
            raise WorldBankRetrievalError(
                "geography_not_approved", "Country is outside the approved source coverage."
            )
        if request.indicator_code not in approval["indicator_codes"]:
            raise WorldBankRetrievalError(
                "indicator_not_approved", "Indicator is not approved for this dataset."
            )

        collected_at = datetime.now(UTC)
        observations: list[dict[str, Any]] = []
        first_url = _build_url(request, 1, approval["dataset_source_id"])
        pages_to_read = 1
        expected_total: int | None = None
        request_count = 0

        for page in range(1, self.max_pages + 1):
            response, page_requests = await self._request(
                _build_url(request, page, approval["dataset_source_id"])
            )
            request_count += page_requests
            if response.status in _RETRYABLE_STATUSES:
                code = "rate_limited" if response.status == 429 else "upstream_unavailable"
                raise WorldBankRetrievalError(
                    code,
                    "World Bank API did not complete the request within the retry limit.",
                    http_status=response.status,
                    request_count=request_count,
                )
            if response.status < 200 or response.status >= 300:
                raise WorldBankRetrievalError(
                    "upstream_error",
                    "World Bank API returned an unsuccessful status.",
                    http_status=response.status,
                    request_count=request_count,
                )
            content_type = response.headers.get("content-type", "")
            if content_type and "json" not in content_type.casefold():
                raise WorldBankRetrievalError(
                    "malformed_content_type",
                    "World Bank response did not use JSON content type.",
                    request_count=request_count,
                    http_status=response.status,
                )
            try:
                metadata, page_observations = _parse_page(response.body)
            except WorldBankRetrievalError as exc:
                exc.request_count = request_count
                exc.http_status = response.status
                raise
            if (
                metadata["page"] != page
                or metadata["pages"] < 0
                or metadata["total"] < 0
                or not 1 <= metadata["per_page"] <= PER_PAGE
                or (metadata["pages"] > 0 and metadata["pages"] < page)
            ):
                raise WorldBankRetrievalError(
                    "malformed_metadata",
                    "World Bank pagination metadata is inconsistent.",
                    request_count=request_count,
                    http_status=response.status,
                )
            if metadata["pages"] == 0 and metadata["total"] != 0:
                raise WorldBankRetrievalError(
                    "malformed_metadata",
                    "World Bank pagination metadata reports records without pages.",
                    request_count=request_count,
                    http_status=response.status,
                )
            if (
                len(page_observations) > PER_PAGE
                or metadata["total"] > metadata["pages"] * PER_PAGE
            ):
                raise WorldBankRetrievalError(
                    "malformed_metadata",
                    "World Bank response exceeds the requested page-size contract.",
                    request_count=request_count,
                    http_status=response.status,
                )
            if metadata["pages"] > self.max_pages:
                raise WorldBankRetrievalError(
                    "pagination_limit",
                    "World Bank result exceeds the configured page limit.",
                    request_count=request_count,
                    http_status=response.status,
                )
            if page == 1:
                pages_to_read = metadata["pages"]
                expected_total = metadata["total"]
            elif metadata["pages"] != pages_to_read or metadata["total"] != expected_total:
                raise WorldBankRetrievalError(
                    "malformed_metadata",
                    "World Bank pagination metadata changed during collection.",
                    request_count=request_count,
                    http_status=response.status,
                )
            observations.extend(page_observations)
            if page >= pages_to_read:
                break
        else:
            raise WorldBankRetrievalError(
                "pagination_limit",
                "World Bank pagination limit was reached.",
                request_count=request_count,
            )

        for item in observations:
            indicator = item.get("indicator")
            if (
                item.get("countryiso3code") != request.country_code
                or not isinstance(item.get("date"), str)
                or not item["date"].isdigit()
                or not request.start_year <= int(item["date"]) <= request.end_year
                or not isinstance(indicator, dict)
                or indicator.get("id") != request.indicator_code
            ):
                raise WorldBankRetrievalError(
                    "observation_mismatch",
                    "World Bank returned an observation outside the requested series.",
                    request_count=request_count,
                )
            value = item.get("value")
            if value is not None and (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or (isinstance(value, float) and not isfinite(value))
            ):
                raise WorldBankRetrievalError(
                    "invalid_observation",
                    "World Bank returned a non-numeric observation.",
                    request_count=request_count,
                )

        return WorldBankCollection(
            observations=tuple(observations),
            request_url=first_url,
            collected_at=collected_at,
            pages_read=pages_to_read,
            request_count=request_count,
            total_records=len(observations),
            outcome="empty" if not observations else "success",
        )

    async def _request(self, url: str) -> tuple[HttpResponse, int]:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "api.worldbank.org"
            or not parsed.path.startswith("/v2/country/")
            or "/indicator/" not in parsed.path
        ):
            raise WorldBankRetrievalError(
                "unsafe_destination", "Constructed URL is outside the adapter contract."
            )
        last_error: WorldBankRetrievalError | None = None
        request_count = 0
        for attempt in range(self.max_attempts):
            request_count += 1
            try:
                response = await self.transport.get(
                    url, timeout=self.timeout, max_bytes=self.max_response_bytes
                )
            except WorldBankRetrievalError as exc:
                exc.request_count = request_count
                if exc.code in {"redirect_rejected", "response_too_large", "unsafe_destination"}:
                    raise
                last_error = exc
                if attempt + 1 >= self.max_attempts:
                    raise
                await asyncio.sleep(0.25 * (attempt + 1))
                continue
            if len(response.body) > self.max_response_bytes:
                raise WorldBankRetrievalError(
                    "response_too_large",
                    "World Bank response exceeded the size limit.",
                    request_count=request_count,
                )
            if response.status in {301, 302, 303, 307, 308}:
                raise WorldBankRetrievalError(
                    "redirect_rejected",
                    "World Bank API redirects are not followed.",
                    http_status=response.status,
                    request_count=request_count,
                )
            if response.status not in _RETRYABLE_STATUSES or attempt + 1 >= self.max_attempts:
                return response, request_count
            if response.status == 429:
                retry_after = response.headers.get("retry-after", "1")
                try:
                    delay = float(retry_after)
                except ValueError:
                    return response, request_count
                if not 0 <= delay <= 5:
                    return response, request_count
                await asyncio.sleep(max(delay, 1.0))
            else:
                await asyncio.sleep(0.25 * (attempt + 1))
        if last_error is not None:
            raise last_error
        raise WorldBankRetrievalError("network_unavailable", "World Bank API request failed.")
