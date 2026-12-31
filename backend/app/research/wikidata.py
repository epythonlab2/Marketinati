"""Policy-gated, bounded adapter for the Wikidata Query Service."""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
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

WIKIDATA_ENDPOINT = "https://query.wikidata.org/sparql"
MAX_RESPONSE_BYTES = 1_000_000
MAX_RESULTS = 25
REQUEST_TIMEOUT_SECONDS = 12.0
MAX_ATTEMPTS = 2
_MIN_REQUEST_INTERVAL = 1.0
_REQUEST_LOCK = asyncio.Lock()
_LAST_REQUEST = 0.0


class WikidataRetrievalError(Exception):
    """Classified retrieval failure safe to expose through the API."""

    def __init__(
        self, code: str, message: str, *, http_status: int | None = None, request_count: int = 0
    ):
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.request_count = request_count


@dataclass(frozen=True, slots=True)
class WikidataRequest:
    """A bounded English-label search, not arbitrary SPARQL."""

    search_term: str
    limit: int = 10

    def __post_init__(self) -> None:
        term = self.search_term.strip()
        if not 2 <= len(term) <= 100 or any(ord(char) < 32 for char in term):
            raise ValueError("search_term must contain 2 to 100 printable characters.")
        if (
            isinstance(self.limit, bool)
            or not isinstance(self.limit, int)
            or not 1 <= self.limit <= MAX_RESULTS
        ):
            raise ValueError(f"limit must be between 1 and {MAX_RESULTS}.")
        object.__setattr__(self, "search_term", term)


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: bytes


@dataclass(frozen=True, slots=True)
class WikidataCollection:
    entities: tuple[dict[str, Any], ...]
    request_url: str
    collected_at: datetime
    request_count: int
    outcome: str


class AsyncHttpTransport(Protocol):
    async def get(self, url: str, *, timeout: float, max_bytes: int) -> HttpResponse: ...


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibTransport:
    """Standard-library HTTPS transport pinned to the official endpoint host."""

    async def get(self, url: str, *, timeout: float, max_bytes: int) -> HttpResponse:
        return await asyncio.to_thread(self._get_sync, url, timeout, max_bytes)

    @staticmethod
    def _get_sync(url: str, timeout: float, max_bytes: int) -> HttpResponse:
        parsed = urlparse(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "query.wikidata.org"
            or parsed.path != "/sparql"
        ):
            raise WikidataRetrievalError(
                "unsafe_destination", "Request destination is not allowed."
            )
        request = Request(
            url,
            headers={
                "Accept": "application/sparql-results+json",
                "User-Agent": "Marketinati/0.1 (local-first research application)",
            },
        )
        try:
            with build_opener(_NoRedirectHandler).open(request, timeout=timeout) as response:
                body = response.read(max_bytes + 1)
                if len(body) > max_bytes:
                    raise WikidataRetrievalError(
                        "response_too_large", "Wikidata response exceeded the size limit."
                    )
                return HttpResponse(
                    response.status, {k.lower(): v for k, v in response.headers.items()}, body
                )
        except HTTPError as exc:
            if exc.code in {301, 302, 303, 307, 308}:
                raise WikidataRetrievalError(
                    "redirect_rejected",
                    "Wikidata redirects are not followed.",
                    http_status=exc.code,
                ) from exc
            body = exc.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise WikidataRetrievalError(
                    "response_too_large", "Wikidata error response exceeded the size limit."
                ) from exc
            return HttpResponse(exc.code, {k.lower(): v for k, v in exc.headers.items()}, body)
        except URLError as exc:
            raise WikidataRetrievalError(
                "network_unavailable", "Wikidata query service is unavailable."
            ) from exc


def _escape_sparql_string(value: str) -> str:
    """Encode user text as a SPARQL string literal, never as query syntax."""
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")


def build_query(request: WikidataRequest) -> str:
    """Build one fixed-shape, English-label query with a hard result cap."""
    escaped_search = _escape_sparql_string(request.search_term.casefold())
    return (
        "SELECT ?item ?itemLabel ?itemDescription WHERE {\n"
        "  SERVICE wikibase:mwapi {\n"
        '    bd:serviceParam wikibase:api "EntitySearch" ;\n'
        '                   wikibase:endpoint "www.wikidata.org" ;\n'
        f'                   mwapi:search "{escaped_search}" ;\n'
        '                   mwapi:language "en" .\n'
        "    ?item wikibase:apiOutputItem mwapi:item .\n"
        "  }\n"
        '  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }\n'
        "  OPTIONAL { ?item schema:description ?itemDescription . "
        'FILTER(LANG(?itemDescription) = "en") }\n'
        f" }} LIMIT {request.limit}"
    )


def _approval(source: Source) -> None:
    if source.source_origin != SourceOrigin.PUBLIC.value or source.terms_reviewed is not True:
        raise WikidataRetrievalError(
            "source_not_approved", "Source is not approved for public retrieval."
        )
    if (source.canonical_url or "").rstrip("/") != WIKIDATA_ENDPOINT or (
        source.publisher or ""
    ).casefold() not in {"wikidata", "wikimedia foundation"}:
        raise WikidataRetrievalError(
            "source_not_approved", "Source does not match the Wikidata endpoint policy."
        )
    raw = (source.metadata_json or {}).get("registry")
    try:
        metadata = SourceRegistryMetadata.model_validate(raw)
    except Exception as exc:
        raise WikidataRetrievalError(
            "source_not_approved", "Wikidata source registry metadata is missing or invalid."
        ) from exc
    if (
        metadata.origin != SourceOrigin.PUBLIC
        or metadata.access_method != "public_api"
        or metadata.permission_status != PermissionStatus.PERMITTED
        or (metadata.canonical_location or "").rstrip("/") != WIKIDATA_ENDPOINT
        or (metadata.publisher or "").casefold() not in {"wikidata", "wikimedia foundation"}
        or evaluate_source_eligibility(metadata).status != EligibilityStatus.ELIGIBLE
    ):
        raise WikidataRetrievalError(
            "source_not_eligible", "Wikidata source requires explicit permission and terms review."
        )


def _parse_response(body: bytes, requested_limit: int) -> tuple[dict[str, Any], ...]:
    try:
        payload = json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WikidataRetrievalError("malformed_json", "Wikidata returned malformed JSON.") from exc
    bindings = payload.get("results", {}).get("bindings") if isinstance(payload, dict) else None
    if not isinstance(bindings, list) or len(bindings) > requested_limit:
        raise WikidataRetrievalError(
            "malformed_payload", "Wikidata returned an unexpected result structure."
        )
    normalized = []
    for row in bindings:
        if not isinstance(row, dict):
            raise WikidataRetrievalError(
                "malformed_binding", "Wikidata returned an invalid entity binding."
            )
        item = row.get("item", {}).get("value") if isinstance(row.get("item"), dict) else None
        label = (
            row.get("itemLabel", {}).get("value")
            if isinstance(row.get("itemLabel"), dict)
            else None
        )
        description = (
            row.get("itemDescription", {}).get("value")
            if isinstance(row.get("itemDescription"), dict)
            else None
        )
        match = re.fullmatch(r"https://www\.wikidata\.org/entity/(Q[1-9][0-9]*)", item or "")
        if not match or not isinstance(label, str) or not label.strip():
            raise WikidataRetrievalError(
                "invalid_entity", "Wikidata returned an invalid entity identifier or label."
            )
        if description is not None and not isinstance(description, str):
            raise WikidataRetrievalError(
                "invalid_entity", "Wikidata returned an invalid entity description."
            )
        normalized.append(
            {
                "entity_id": match.group(1),
                "entity_url": item,
                "label": label.strip(),
                "description": description.strip()
                if isinstance(description, str) and description.strip()
                else None,
            }
        )
    return tuple(normalized)


class WikidataAdapter:
    """Retrieve bounded, normalized entity matches from the fixed SPARQL endpoint."""

    def __init__(
        self,
        transport: AsyncHttpTransport | None = None,
        *,
        timeout: float = REQUEST_TIMEOUT_SECONDS,
    ):
        if not 0 < timeout <= 30:
            raise ValueError("timeout must be greater than 0 and no more than 30 seconds.")
        self.transport = transport or UrllibTransport()
        self.timeout = timeout

    async def collect(self, source: Source, request: WikidataRequest) -> WikidataCollection:
        _approval(source)
        query = build_query(request)
        url = f"{WIKIDATA_ENDPOINT}?{urlencode({'query': query, 'format': 'json'})}"
        global _LAST_REQUEST
        last_error = None
        for attempt in range(MAX_ATTEMPTS):
            async with _REQUEST_LOCK:
                loop = asyncio.get_running_loop()
                delay = _MIN_REQUEST_INTERVAL - (loop.time() - _LAST_REQUEST)
                if delay > 0:
                    await asyncio.sleep(delay)
                _LAST_REQUEST = loop.time()
                try:
                    response = await self.transport.get(
                        url, timeout=self.timeout, max_bytes=MAX_RESPONSE_BYTES
                    )
                except WikidataRetrievalError as exc:
                    exc.request_count = attempt + 1
                    last_error = exc
                    if attempt + 1 == MAX_ATTEMPTS:
                        raise
                    continue
            if len(response.body) > MAX_RESPONSE_BYTES:
                raise WikidataRetrievalError(
                    "response_too_large",
                    "Wikidata response exceeded the size limit.",
                    request_count=attempt + 1,
                )
            if response.status == 429:
                if attempt + 1 == MAX_ATTEMPTS:
                    raise WikidataRetrievalError(
                        "rate_limited",
                        "Wikidata rate limit reached; retrieval stopped.",
                        http_status=429,
                        request_count=attempt + 1,
                    )
                retry_after = response.headers.get("retry-after", "1")
                try:
                    wait = float(retry_after)
                except ValueError:
                    wait = 1.0
                if not 0 <= wait <= 5:
                    raise WikidataRetrievalError(
                        "rate_limited",
                        "Wikidata requested a retry delay outside the safe limit.",
                        http_status=429,
                        request_count=attempt + 1,
                    )
                await asyncio.sleep(max(1.0, wait))
                continue
            if response.status in {500, 502, 503, 504} and attempt + 1 < MAX_ATTEMPTS:
                await asyncio.sleep(1.0)
                continue
            if response.status < 200 or response.status >= 300:
                raise WikidataRetrievalError(
                    "upstream_unavailable",
                    "Wikidata returned an unsuccessful response.",
                    http_status=response.status,
                    request_count=attempt + 1,
                )
            content_type = response.headers.get("content-type", "")
            if content_type and "json" not in content_type.casefold():
                raise WikidataRetrievalError(
                    "malformed_content_type",
                    "Wikidata did not return SPARQL JSON.",
                    http_status=response.status,
                    request_count=attempt + 1,
                )
            entities = _parse_response(response.body, request.limit)
            return WikidataCollection(
                entities,
                url,
                datetime.now(UTC),
                attempt + 1,
                "empty" if not entities else "success",
            )
        if last_error:
            raise last_error
        raise WikidataRetrievalError("upstream_unavailable", "Wikidata retrieval failed.")
