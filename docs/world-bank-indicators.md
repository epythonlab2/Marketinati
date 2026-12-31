# World Bank Indicators retrieval

Marketinati supports a narrow adapter for the World Bank Indicators API v2.
It is not a general URL fetcher or crawler.

## Approval required before retrieval

A source record must have public origin, publisher World Bank, public_api access,
explicit permitted permission status, an eligible registry assessment, and
terms_reviewed=true. Its canonical location must be exactly
https://api.worldbank.org/v2.

The registry must also contain a world_bank_approval record with adapter ID
world_bank_indicators_v2, approved=true, dataset name and World Bank API dataset source ID, approved ISO-3 country
codes, approved indicator codes, license identifier and URL, attribution text,
and a timezone-aware verification timestamp. The requested country and
indicator must be in that approval record.

Approval is dataset-specific. API availability and lack of API-key
authentication do not establish that every dataset or indicator is suitable.
The World Bank states that CC BY 4.0 is the default for datasets it produces
and distributes as open data, while other datasets can have different terms.
Check the actual dataset/indicator terms before approval.

## Request and safety limits

- Fixed HTTPS host: api.worldbank.org.
- Fixed API v2 path: /v2/country/{ISO3}/indicator/{indicator}.
- Explicit World Bank dataset source ID, JSON response format, year range,
  100 records per page.
- Maximum five pages, two attempts per page, ten-second request timeout,
  and two-megabyte response cap.
- Redirects are rejected. No arbitrary URLs, custom hosts, user-controlled
  headers, proxying, scraping, or authentication bypass.
- Transient 429/5xx responses receive at most one bounded retry. Retry-After
  is respected only for short numeric delays; otherwise the rate limit is
  returned without retry.

## Retrieval history

Each operation creates a durable source-fetch-attempt record, including the
requested series, terminal status, request count, HTTP status when available,
result count, error code, collection metadata, and timestamps. Recent attempts
can be inspected through GET /api/v1/sources/{source_id}/fetch-attempts.

## Evidence semantics and limitations

Observation values are retained as returned. A missing value remains null and
must never be interpreted as zero. Country, indicator, unit, observation year,
collection timestamp, dataset license, and attribution are retained with
evidence. Sparse, revised, forecast, or unavailable observations must be
disclosed rather than replaced with invented values.

Where CC BY 4.0 applies, cite the World Bank and dataset, link the license,
and identify modifications or transformations. Other licenses must be followed
as recorded for the approved dataset.

## Official references

- Indicators API v2 documentation:
  https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api
- API call structure and pagination:
  https://datahelpdesk.worldbank.org/knowledgebase/articles/898581
- World Bank Data Catalog licenses:
  https://datacatalog.worldbank.org/public-licenses
- Dataset terms:
  https://www.worldbank.org/ext/en/legal/terms-conditions/datasets
