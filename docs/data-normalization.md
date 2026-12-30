# Research Data Normalization

Marketinati normalizes extracted source records before they are reused as research
evidence. The normalization layer is deterministic, provider-neutral, and does not
perform network retrieval or AI inference.

## Raw record and provenance

A raw record carries its original content, research-run UUID, source UUID,
canonical HTTP(S) URL, retrieval timestamp, extraction metadata, and optional
publisher, locator, publication date, geography, and source metadata.

The original content and raw date values are retained in the normalized result.
Required provenance failures are represented as structured issues. A record with
blocking provenance or content issues has `is_valid == False` and must not be
persisted as valid evidence.

Extraction metadata must be a non-empty mapping with non-empty string keys.
Retrieval timestamps must be valid timezone-aware datetimes and are converted to
UTC. Source URLs must use HTTP or HTTPS and include a host.

## Text normalization

Text is normalized to Unicode NFC, line endings are converted to LF, and leading
and trailing whitespace is removed. Internal wording, punctuation, line breaks,
and spacing are not rewritten. The raw content remains available unchanged.

The SHA-256 fingerprint is calculated from UTF-8 encoded normalized content.
The fingerprint is stable for the same normalized text.

## Dates

Retrieval timestamps require timezone information. They are normalized to UTC.

Publication values are normalized only when unambiguous:
- ISO calendar dates such as `2026-12-20` remain date-only values.
- Timezone-aware datetimes are converted to UTC.
- Ambiguous formats and timezone-naive datetimes are preserved as raw values
  and reported with an issue. No timezone or date ordering is guessed.

## Geography

Geography is accepted only from fields supplied by the caller. Field names and
values must be non-empty strings. Values are trimmed but are not geocoded,
translated, inferred, or supplemented. Missing geography remains missing.

## Evidence persistence

Use `persist_normalized_evidence(session, record)` to persist a valid normalized
record. It writes normalized text to `evidence.content`, the SHA-256 fingerprint
to `evidence.content_hash`, and the research-run/source UUIDs to their foreign-key
columns.

The evidence metadata document retains raw content, canonical URL, publisher,
geography, extraction metadata, source metadata, raw retrieval/publication date
values, and structured normalization issues. Metadata values are converted to
JSON-safe primitives before any database write; unsupported values are rejected.

Timezone-aware publication datetimes are stored in `evidence.published_at`.
Date-only publication values remain date-only strings in metadata and are not
converted to midnight timestamps. The normalized retrieval timestamp is stored
in `evidence.captured_at`.

Persistence uses the database unique constraint on
`(research_run_id, source_id, content_hash)`. PostgreSQL arbitrates concurrent
inserts: a duplicate insert returns the existing evidence row with
`created == False`; a new row returns `created == True`. The repository does
not commit or roll back. The caller owns the surrounding transaction.

Invalid records and invalid persistence fields are rejected before database
writes. Independent source UUIDs remain independent evidence even when their
normalized content hashes match.

## Exact duplicate policy

The content fingerprint alone is not a global identity. The duplicate key is
the tuple:

`(research_run_id, source_id, content_hash)`

This matches the existing evidence uniqueness scope. Repeated normalized content
from the same source in the same research run has the same duplicate key.
Identical content from different source UUIDs has a different key and remains
separate evidence with independent provenance.

No semantic similarity, paraphrase matching, or cross-source evidence merging
is performed.

## Limitations

Normalization does not discover sources, retrieve pages, scrape websites, govern
the source registry, import user files, verify publisher identity, validate
geographic truth, or infer missing metadata. It does not decide whether a claim
is true. Structured issues must be reviewed by downstream processing rather than
silently discarded.

## Project and source repositories

Project persistence is provided by `backend.app.research.project_repository`:
- `create_project` validates project fields, adds the ORM entity, and flushes it.
- `get_project` retrieves a project by UUID and returns `None` when absent.
- `list_projects` supports optional status filtering and bounded pagination. Results are ordered by update time and UUID for stable pages.

Source persistence is provided by `backend.app.research.source_repository`:
- `create_source` validates the project UUID, HTTP(S) canonical URL, source type, and optional metadata before adding and flushing the entity.
- `get_source` retrieves a source by UUID and returns `None` when absent.
- `list_sources` requires a project or research-run scope. Research-run filtering joins evidence, because the existing Source model has no direct research-run relationship. When both scopes are supplied, both filters apply. Results are distinct and ordered by creation time and UUID.

Both repositories cap page size at 100 and reject negative offsets. They may flush to surface database constraints, but never commit or roll back. The service or API layer that opens the transaction remains responsible for its outcome.

 
## Finding, competitor, and report repositories

Finding persistence is provided by `backend.app.research.finding_repository`. `create_finding` validates the epistemic classification, confidence, support status, required claim text, metadata, and evidence identifiers. Evidence links are accepted only when every evidence row belongs to the same research run as the finding. `get_finding` retrieves by UUID; `list_findings` is scoped to one run and supports classification and support-status filters.

Competitor persistence is provided by `backend.app.research.competitor_repository`. `create_competitor` verifies that the selected research run exists and belongs to the supplied project before writing. Website URLs must be HTTP(S); strengths and weaknesses are stored as validated string lists. `get_competitor` retrieves by UUID; `list_competitors` requires a project or run scope and intersects both filters when both are supplied.

Report persistence is provided by `backend.app.research.report_repository`. `create_report` validates the run UUID, title, report status, format, JSON-compatible structured content, and optional timezone-aware generation timestamp. `get_report` retrieves by UUID; `list_reports` is scoped to one run and supports status and format filters.

All three repositories use deterministic creation-time and UUID ordering, cap page size at 100, and reject invalid identifiers and pagination values before querying. JSON documents reject unsupported values and non-finite numbers. Each create operation adds and flushes but never commits or rolls back; the caller owns the transaction. These repositories persist supplied research observations and report data only. They do not discover competitors, infer findings, assess truth, or generate report content.
