"""Mocked contract tests for the bounded World Bank Indicators adapter."""

import asyncio
import json
from datetime import UTC
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from backend.app.main import app
from backend.app.research.source_registry import WorldBankRetrievalApproval
from backend.app.research.world_bank import (
    MAX_RESPONSE_BYTES,
    HttpResponse,
    WorldBankIndicatorsAdapter,
    WorldBankRequest,
    WorldBankRetrievalError,
    _build_url,
)


def approved_source():
    registry = {
        "origin": "public",
        "category": "government",
        "publisher": "World Bank",
        "canonical_location": "https://api.worldbank.org/v2",
        "access_method": "public_api",
        "permission_status": "permitted",
        "geographic_coverage": ["Ethiopia"],
        "language_coverage": ["English"],
        "world_bank_approval": {
            "adapter_id": "world_bank_indicators_v2",
            "approved": True,
            "dataset_name": "World Development Indicators",
            "dataset_source_id": 2,
            "country_codes": ["ETH"],
            "indicator_codes": ["SP.POP.TOTL"],
            "license_identifier": "CC BY 4.0",
            "license_url": "https://datacatalog.worldbank.org/public-licenses",
            "attribution": "Source: World Bank, World Development Indicators.",
            "verified_at": "2026-12-30T00:00:00Z",
        },
    }
    return SimpleNamespace(
        source_origin="public",
        publisher="World Bank",
        terms_reviewed=True,
        canonical_url="https://api.worldbank.org/v2",
        metadata_json={"registry": registry},
    )


def make_request():
    return WorldBankRequest("eth", "sp.pop.totl", 2000, 2024)


def response(observations, *, page=1, pages=1, total=None, status=200, headers=None):
    metadata = {
        "page": page,
        "pages": pages,
        "per_page": 100,
        "total": len(observations) if total is None else total,
    }
    return HttpResponse(
        status,
        headers or {"content-type": "application/json"},
        json.dumps([metadata, observations]).encode(),
    )


def observation(value=123):
    return {
        "countryiso3code": "ETH",
        "date": "2020",
        "value": value,
        "unit": "",
        "obs_status": "",
        "decimal": 0,
        "indicator": {"id": "SP.POP.TOTL", "value": "Population, total"},
        "country": {"id": "ETH", "value": "Ethiopia"},
    }


class FakeTransport:
    def __init__(self, responses):
        self.responses = list(responses)
        self.urls = []

    async def get(self, url, *, timeout, max_bytes):
        self.urls.append(url)
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def run(coro):
    return asyncio.run(coro)


def test_approval_schema_requires_timezone_and_valid_codes():
    valid = {
        "adapter_id": "world_bank_indicators_v2",
        "approved": True,
        "dataset_name": "World Development Indicators",
        "dataset_source_id": 2,
        "country_codes": ["eth"],
        "indicator_codes": ["sp.pop.totl"],
        "license_identifier": "CC BY 4.0",
        "license_url": "https://example.org/license",
        "attribution": "World Bank",
        "verified_at": "2026-12-30T00:00:00Z",
    }
    approval = WorldBankRetrievalApproval.model_validate(valid)
    assert approval.country_codes == ["ETH"]
    assert approval.indicator_codes == ["SP.POP.TOTL"]
    with pytest.raises(ValidationError):
        WorldBankRetrievalApproval.model_validate({**valid, "country_codes": ["ET"]})
    with pytest.raises(ValidationError):
        WorldBankRetrievalApproval.model_validate({**valid, "verified_at": "2026-12-30T00:00:00"})


def test_world_bank_route_is_registered_in_openapi():
    paths = app.openapi()["paths"]
    assert "/api/v1/sources/{source_id}/world-bank/retrieve" in paths
    assert "/api/v1/sources/{source_id}/fetch-attempts" in paths


def test_request_validates_country_indicator_and_years():
    assert make_request().country_code == "ETH"
    with pytest.raises(ValueError):
        WorldBankRequest("ET", "SP.POP.TOTL", 2000, 2024)
    with pytest.raises(ValueError):
        WorldBankRequest("ETH", "https://example.com", 2000, 2024)
    with pytest.raises(ValueError):
        WorldBankRequest("ETH", "SP.POP.TOTL", 2025, 2024)


def test_url_is_fixed_https_host_and_uses_bounded_parameters():
    url = _build_url(make_request(), 1, 2)
    assert url.startswith("https://api.worldbank.org/v2/country/ETH/indicator/SP.POP.TOTL?")
    assert "format=json" in url
    assert "date=2000%3A2024" in url
    assert "per_page=100" in url
    assert "source=2" in url
    with pytest.raises(ValueError):
        _build_url(make_request(), 1, 0)


def test_unapproved_source_is_blocked_before_network_access():
    transport = FakeTransport([])
    source = approved_source()
    source.metadata_json["registry"]["world_bank_approval"]["approved"] = False
    with pytest.raises(WorldBankRetrievalError, match="Dataset-level retrieval approval"):
        run(WorldBankIndicatorsAdapter(transport).collect(source, make_request()))
    assert transport.urls == []


def test_ineligible_source_is_blocked_before_network_access():
    transport = FakeTransport([])
    source = approved_source()
    source.metadata_json["registry"]["permission_status"] = "unknown"
    with pytest.raises(WorldBankRetrievalError):
        run(WorldBankIndicatorsAdapter(transport).collect(source, make_request()))
    assert transport.urls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source_origin", "user_provided"),
        ("terms_reviewed", False),
    ],
)
def test_non_public_or_unreviewed_source_is_blocked(field, value):
    transport = FakeTransport([])
    source = approved_source()
    setattr(source, field, value)
    with pytest.raises(WorldBankRetrievalError):
        run(WorldBankIndicatorsAdapter(transport).collect(source, make_request()))
    assert transport.urls == []


def test_country_or_indicator_mismatch_is_blocked_before_network():
    transport = FakeTransport([])
    adapter = WorldBankIndicatorsAdapter(transport)
    with pytest.raises(WorldBankRetrievalError, match="Country"):
        run(adapter.collect(approved_source(), WorldBankRequest("KEN", "SP.POP.TOTL", 2000, 2024)))
    with pytest.raises(WorldBankRetrievalError, match="Indicator"):
        run(
            adapter.collect(
                approved_source(), WorldBankRequest("ETH", "NY.GDP.MKTP.CD", 2000, 2024)
            )
        )
    assert transport.urls == []


def test_collects_valid_observations_and_preserves_missing_values():
    transport = FakeTransport([response([observation(123), observation(None)])])
    result = run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert result.outcome == "success"
    assert result.total_records == 2
    assert result.observations[0]["value"] == 123
    assert result.observations[1]["value"] is None
    assert result.collected_at.tzinfo == UTC
    assert result.request_count == 1


def test_empty_result_is_not_converted_to_zero():
    transport = FakeTransport([response([])])
    result = run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert result.outcome == "empty"
    assert result.observations == ()


def test_pagination_reads_only_reported_pages_within_cap():
    transport = FakeTransport(
        [
            response([observation(1)], page=1, pages=2, total=2),
            response([observation(2)], page=2, pages=2, total=2),
        ]
    )
    result = run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert result.pages_read == 2
    assert result.total_records == 2
    assert len(transport.urls) == 2


def test_pagination_limit_is_enforced():
    transport = FakeTransport([response([observation()], pages=6, total=600)])
    with pytest.raises(WorldBankRetrievalError, match="page limit"):
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (b"not-json", "malformed_json"),
        (b"{}", "malformed_payload"),
        (json.dumps([{"page": "one", "pages": 1, "total": 1}, []]).encode(), "malformed_metadata"),
    ],
)
def test_malformed_payloads_are_rejected(body, code):
    transport = FakeTransport([HttpResponse(200, {}, body)])
    with pytest.raises(WorldBankRetrievalError) as exc:
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert exc.value.code == code


def test_observation_year_must_be_inside_requested_range():
    item = observation()
    item["date"] = "1999"
    transport = FakeTransport([response([item])])
    with pytest.raises(WorldBankRetrievalError):
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))


def test_observation_must_match_requested_series():
    item = observation()
    item["countryiso3code"] = "KEN"
    transport = FakeTransport([response([item])])
    with pytest.raises(WorldBankRetrievalError, match="outside the requested series"):
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))


def test_transient_status_is_retried_once_then_succeeds():
    transport = FakeTransport([HttpResponse(503, {}, b""), response([observation()])])
    result = run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert result.outcome == "success"
    assert len(transport.urls) == 2
    assert result.request_count == 2


def test_rate_limit_respects_retry_after_and_returns_after_retry_budget():
    transport = FakeTransport(
        [
            HttpResponse(429, {"retry-after": "0"}, b""),
            HttpResponse(429, {"retry-after": "0"}, b""),
        ]
    )
    with pytest.raises(WorldBankRetrievalError) as exc:
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
    assert exc.value.code == "rate_limited"


def test_redirect_and_oversize_responses_are_rejected():
    for result in (
        HttpResponse(302, {}, b""),
        HttpResponse(200, {}, b"x" * (MAX_RESPONSE_BYTES + 1)),
    ):
        transport = FakeTransport([result])
        with pytest.raises(WorldBankRetrievalError):
            run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))
        assert len(transport.urls) == 1


def test_non_finite_observation_values_are_rejected():
    item = observation(float("nan"))
    transport = FakeTransport([response([item])])
    with pytest.raises(WorldBankRetrievalError, match="non-numeric"):
        run(WorldBankIndicatorsAdapter(transport).collect(approved_source(), make_request()))


def test_adapter_safety_limits_cannot_be_raised():
    with pytest.raises(ValueError):
        WorldBankIndicatorsAdapter(max_pages=100)
    with pytest.raises(ValueError):
        WorldBankIndicatorsAdapter(max_response_bytes=MAX_RESPONSE_BYTES + 1)
