"""Mocked contract tests for the bounded Wikidata adapter."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from backend.app.research.wikidata import (
    MAX_RESPONSE_BYTES,
    HttpResponse,
    WikidataAdapter,
    WikidataRequest,
    WikidataRetrievalError,
    _parse_response,
    build_query,
)


def approved_source():
    return SimpleNamespace(
        source_origin="public",
        publisher="Wikidata",
        canonical_url="https://query.wikidata.org/sparql",
        terms_reviewed=True,
        metadata_json={
            "registry": {
                "origin": "public",
                "category": "dataset",
                "publisher": "Wikidata",
                "canonical_location": "https://query.wikidata.org/sparql",
                "access_method": "public_api",
                "permission_status": "permitted",
                "geographic_coverage": ["global"],
                "language_coverage": ["English"],
            }
        },
    )


def run(coro):
    return asyncio.run(coro)


def binding(qid="Q42", label="Douglas Adams", description="English writer"):
    row = {
        "item": {"type": "uri", "value": f"https://www.wikidata.org/entity/{qid}"},
        "itemLabel": {"type": "literal", "value": label},
    }
    if description is not None:
        row["itemDescription"] = {"type": "literal", "value": description}
    return row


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


def test_request_and_query_are_bounded_and_escape_user_text():
    request = WikidataRequest('A "quoted"\\ term', 5)
    query = build_query(request)
    assert "LIMIT 5" in query
    assert '\\"quoted\\"' in query
    assert "SERVICE wikibase:label" in query
    with pytest.raises(ValueError):
        WikidataRequest("x", 1)
    with pytest.raises(ValueError):
        WikidataRequest("valid", 26)


def test_approval_blocks_before_network():
    transport = FakeTransport([])
    source = approved_source()
    source.terms_reviewed = False
    with pytest.raises(WikidataRetrievalError, match="not approved"):
        run(WikidataAdapter(transport).collect(source, WikidataRequest("Ethiopia")))
    assert transport.urls == []


def test_parses_qid_and_optional_description_without_inventing_values():
    parsed = _parse_response(
        json.dumps({"results": {"bindings": [binding(description=None)]}}).encode(), 10
    )
    assert parsed[0]["entity_id"] == "Q42"
    assert parsed[0]["description"] is None


@pytest.mark.parametrize(
    "row",
    [
        binding(qid="Q0"),
        binding(qid="not-a-qid"),
        {"itemLabel": {"value": "Missing item"}},
    ],
)
def test_rejects_invalid_entity_identifiers(row):
    with pytest.raises(WikidataRetrievalError):
        _parse_response(json.dumps({"results": {"bindings": [row]}}).encode(), 10)


def test_collect_returns_normalized_matches():
    transport = FakeTransport(
        [
            HttpResponse(
                200,
                {"content-type": "application/sparql-results+json"},
                json.dumps({"results": {"bindings": [binding()]}}).encode(),
            )
        ]
    )
    result = run(
        WikidataAdapter(transport).collect(approved_source(), WikidataRequest("Douglas Adams"))
    )
    assert result.outcome == "success"
    assert result.entities[0]["entity_id"] == "Q42"
    assert len(transport.urls) == 1


def test_rate_limit_stops_after_bounded_retry_budget():
    transport = FakeTransport(
        [
            HttpResponse(429, {"retry-after": "0"}, b""),
            HttpResponse(429, {"retry-after": "0"}, b""),
        ]
    )
    with pytest.raises(WikidataRetrievalError) as exc:
        run(WikidataAdapter(transport).collect(approved_source(), WikidataRequest("Ethiopia")))
    assert exc.value.code == "rate_limited"


def test_response_size_and_binding_count_are_capped():
    with pytest.raises(WikidataRetrievalError):
        _parse_response(
            json.dumps({"results": {"bindings": [binding(), binding("Q1")]}}).encode(), 1
        )
    transport = FakeTransport([HttpResponse(200, {}, b"x" * (MAX_RESPONSE_BYTES + 1))])
    with pytest.raises(WikidataRetrievalError):
        run(WikidataAdapter(transport).collect(approved_source(), WikidataRequest("Ethiopia")))
