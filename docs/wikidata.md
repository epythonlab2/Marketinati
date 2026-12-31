# Wikidata SPARQL evidence adapter

Marketinati's Wikidata adapter is an opt-in, policy-gated source integration. It uses only the fixed HTTPS endpoint `https://query.wikidata.org/sparql`; clients cannot supply SPARQL or an endpoint URL.

## Approval requirements

Before any request, the registered source must be public, have terms reviewed, identify Wikidata or the Wikimedia Foundation as publisher, declare the exact HTTPS endpoint, use `public_api`, and have `permitted` permission status. Source eligibility must also be `eligible`. Registration metadata is an administrative assessment, not independent verification of upstream terms.

Wikidata structured data is released under CC0 1.0. Evidence retains the entity URL, retrieval timestamp, endpoint, publisher, license identifier, and attribution.

## Retrieval controls

- English-label substring search only; user text is encoded as a SPARQL literal.
- Maximum 25 results and 100 characters per search term.
- Fixed endpoint and HTTPS-only transport; redirects are rejected.
- 12-second request timeout, 1 MB response cap, at most two attempts.
- One-second minimum inter-request pacing, shared within the application process.
- SPARQL JSON response validation and strict Wikidata QID/URI validation.
- 429 responses honor only bounded Retry-After values; repeated or excessive throttling stops retrieval.
- No arbitrary SPARQL, user-controlled URLs, crawler, or live-network test.

## Limitations

Wikidata is community-maintained and incomplete. Search results can contain duplicates, stale labels, missing descriptions, and ambiguous matches. Failure to find an entity is not evidence that it does not exist. Presence in Wikidata does not prove that a business exists, is active, or has market demand. Treat results as leads for corroboration, not as market-size or demand measurements.

## API

- `POST /api/v1/sources/{source_id}/wikidata/retrieve`
- `GET /api/v1/sources/{source_id}/wikidata/fetch-attempts?limit=20`

Retrieval requires an active research run belonging to the same project as the registered source.
