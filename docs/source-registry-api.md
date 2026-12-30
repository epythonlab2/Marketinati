# Source Registry and Evidence API

All routes are under `/api/v1`.

## Register a public source

`POST /projects/{project_id}/sources`

The request contains a title and the structured registry metadata defined by
`SourceRegistryMetadata`: origin, category, publisher, canonical location,
access method, permission status, restrictions, geographic and language
coverage, update cadence, freshness, reliability, limitations, and provenance
notes.

The response includes the deterministic eligibility status and reason codes.
This assessment uses declared metadata only. It does not independently verify
publisher identity, legal permission, availability, factual reliability, or
source content. An `eligible` result is not authorization to retrieve data.

Registration performs no network request. The source remains in its initial
pending state and records `retrieval_performed: false`. Retrieval must be
implemented and approved separately after the source catalogue and access
conditions have been reviewed.

User-provided material cannot be registered through this public-source route.
Use the dedicated note and CSV evidence endpoints so origin and import
provenance remain explicit.

## Retrieve and list sources

- `GET /sources/{source_id}` retrieves one registered source.
- `GET /projects/{project_id}/sources?limit=20&offset=0` lists sources for a project.
- An optional `run_id` narrows the list to sources referenced by evidence in
  that run. The run must belong to the supplied project.

Source lists are ordered deterministically and accept a page size from 1 to
100 and a non-negative offset.

## List evidence

`GET /research-runs/{run_id}/evidence?limit=20&offset=0`

Evidence is ordered by capture timestamp and UUID, newest first. Page size is
bounded to 100. Each item retains its source and research-run identifiers and
the existing provenance metadata.

## Error behavior

- 404: project, run, or source does not exist.
- 409: a run does not belong to the requested project.
- 422: invalid source metadata, unsupported origin, or invalid pagination.
- 201: source metadata registered successfully.

No endpoint in this API discovers, fetches, scrapes, or crawls external sources.
