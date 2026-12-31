"""API-level tests for World Bank retrieval persistence and idempotency."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

from backend.app.api import world_bank as world_bank_api
from backend.app.research.world_bank import WorldBankRetrievalError
from backend.app.schemas.world_bank import WorldBankRetrievalRequest


class Transaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None


class FakeAdapter:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error

    async def collect(self, source, request):
        if self.error is not None:
            raise self.error
        return self.result


def make_source():
    return SimpleNamespace(
        id=uuid4(),
        project_id=uuid4(),
        source_origin="public",
        publisher="World Bank",
        canonical_url="https://api.worldbank.org/v2",
        terms_reviewed=True,
        fetch_status="pending",
        last_fetched_at=None,
        last_http_status=None,
        metadata_json={
            "registry": {
                "world_bank_approval": {
                    "dataset_name": "World Development Indicators",
                    "dataset_source_id": 2,
                    "license_identifier": "CC BY 4.0",
                    "license_url": "https://datacatalog.worldbank.org/public-licenses",
                    "attribution": "Source: World Bank, World Development Indicators.",
                    "verified_at": "2026-12-30T00:00:00Z",
                }
            }
        },
    )


def make_collection():
    return SimpleNamespace(
        observations=(
            {
                "date": "2020",
                "value": None,
                "unit": "people",
                "obs_status": "",
                "decimal": 0,
                "indicator": {"id": "SP.POP.TOTL", "value": "Population, total"},
                "country": {"id": "ETH", "value": "Ethiopia"},
            },
        ),
        request_url="https://api.worldbank.org/v2/country/ETH/indicator/SP.POP.TOTL?format=json&source=2",
        collected_at=datetime(2026, 12, 30, tzinfo=UTC),
        pages_read=1,
        request_count=1,
        total_records=1,
        outcome="success",
    )


def test_retrieval_persists_provenance_and_reports_duplicate_evidence(monkeypatch):
    source = make_source()
    run = SimpleNamespace(id=uuid4(), project_id=source.project_id, status="running")
    attempt = SimpleNamespace(id=uuid4())
    session = SimpleNamespace(begin=lambda: Transaction())
    created_result = (SimpleNamespace(id=uuid4()), True)
    existing_result = (SimpleNamespace(id=uuid4()), False)
    persistence = AsyncMock(side_effect=[created_result, existing_result])
    finish = AsyncMock()
    create_attempt = AsyncMock(return_value=attempt)
    monkeypatch.setattr(world_bank_api, "get_source", AsyncMock(return_value=source))
    monkeypatch.setattr(world_bank_api, "get_research_run", AsyncMock(return_value=run))
    monkeypatch.setattr(world_bank_api, "create_fetch_attempt", create_attempt)
    monkeypatch.setattr(world_bank_api, "finish_fetch_attempt", finish)
    monkeypatch.setattr(world_bank_api, "persist_normalized_evidence", persistence)
    monkeypatch.setattr(
        world_bank_api,
        "WorldBankIndicatorsAdapter",
        lambda: FakeAdapter(result=make_collection()),
    )
    payload = WorldBankRetrievalRequest(
        research_run_id=run.id,
        country_code="ETH",
        indicator_code="SP.POP.TOTL",
        start_year=2000,
        end_year=2024,
    )

    async def exercise():
        first = await world_bank_api.retrieve_world_bank_evidence(source.id, payload, session)
        second = await world_bank_api.retrieve_world_bank_evidence(source.id, payload, session)
        assert first.evidence_created == 1
        assert first.evidence_existing == 0
        assert second.evidence_created == 0
        assert second.evidence_existing == 1
        assert first.status == "success"
        assert persistence.await_count == 2
        assert finish.await_count == 2
        assert source.fetch_status == "success"
        assert source.last_http_status == 200
        evidence_record = persistence.await_args_list[0].args[1]
        assert evidence_record.publisher == "World Bank"
        assert evidence_record.geography["country_code"] == "ETH"
        assert evidence_record.source_metadata["license_identifier"] == "CC BY 4.0"
        assert evidence_record.source_metadata["license_verified_at"] == "2026-12-30T00:00:00Z"
        assert '"value":null' in evidence_record.raw_content

    asyncio.run(exercise())


def test_policy_failure_is_recorded_without_network_or_evidence(monkeypatch):
    source = make_source()
    run = SimpleNamespace(id=uuid4(), project_id=source.project_id, status="running")
    attempt = SimpleNamespace(id=uuid4())
    session = SimpleNamespace(begin=lambda: Transaction())
    finish = AsyncMock()
    persistence = AsyncMock()
    monkeypatch.setattr(world_bank_api, "get_source", AsyncMock(return_value=source))
    monkeypatch.setattr(world_bank_api, "get_research_run", AsyncMock(return_value=run))
    monkeypatch.setattr(
        world_bank_api,
        "create_fetch_attempt",
        AsyncMock(return_value=attempt),
    )
    monkeypatch.setattr(world_bank_api, "finish_fetch_attempt", finish)
    monkeypatch.setattr(world_bank_api, "persist_normalized_evidence", persistence)
    monkeypatch.setattr(
        world_bank_api,
        "WorldBankIndicatorsAdapter",
        lambda: FakeAdapter(
            error=WorldBankRetrievalError(
                "dataset_not_approved", "Dataset-level retrieval approval is missing."
            )
        ),
    )
    payload = WorldBankRetrievalRequest(
        research_run_id=run.id,
        country_code="ETH",
        indicator_code="SP.POP.TOTL",
        start_year=2000,
        end_year=2024,
    )

    async def exercise():
        result = await world_bank_api.retrieve_world_bank_evidence(source.id, payload, session)
        assert result.status == "blocked"
        assert result.error_code == "dataset_not_approved"
        finish.assert_awaited_once()
        assert finish.await_args.kwargs["status"] == "blocked"
        persistence.assert_not_awaited()
        assert source.fetch_status == "blocked"

    asyncio.run(exercise())
