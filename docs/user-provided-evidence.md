# User-provided research evidence

Marketinati supports manual research notes and UTF-8 CSV imports as supplemental
evidence attached to an existing project and research run.

## Provenance and limitations

Every imported item is stored with origin `user_provided`, an import timestamp,
and `independently_verified: false`. CSV imports also preserve the original
filename and one-based data row number. Supplied titles, context, and reference
URLs are retained as metadata. No publisher, publication date, geography, or
verification status is inferred.

A supplied URL is retained only as a reference. Marketinati does not fetch,
crawl, preview, or otherwise contact it. User-provided records are not eligible
for public-source catalogue approval and are not represented as public sources.

## API

- `POST /api/v1/projects/{project_id}/research-runs/{run_id}/evidence/notes`
  accepts JSON fields `title`, `content`, and optional `context` and
  `reference_url`.
- `POST /api/v1/projects/{project_id}/research-runs/{run_id}/evidence/csv`
  accepts a raw request body with `Content-Type: text/csv` and an
  `X-Filename: research.csv` header.
- `GET /api/v1/research-runs/{run_id}/evidence` lists evidence and its
  provenance metadata.

CSV requires a `content` header. Optional headers are `title`, `context`,
and `reference_url`. Unknown or duplicate headers are rejected.

## Import limits and validation

- Maximum file size: 2 MiB.
- Maximum data rows: 1,000.
- Maximum columns: 10.
- Maximum text field length: 20,000 characters.
- Encoding: UTF-8, with an optional UTF-8 BOM.
- Only files with a `.csv` filename are accepted.

The entire file is validated before persistence. Empty rows, missing content,
extra row values, malformed CSV, unsupported columns, invalid URLs, invalid
encoding, and limit violations reject the complete import. Database writes run
inside one request transaction. CSV values are treated strictly as inert text;
formulas are never evaluated and macros are not supported.

Repeated identical rows in one upload remain distinct records because their
row identity contributes to the evidence fingerprint.
