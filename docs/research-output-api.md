# Findings, competitors, and reports API

The versioned API exposes persistence operations for the three research output
entities. These endpoints store supplied records; they do not run AI analysis,
discover competitors, or generate report content.

## Findings

- `POST /api/v1/research-runs/{run_id}/findings`
- `GET /api/v1/research-runs/{run_id}/findings?limit=20&offset=0`
- `GET /api/v1/findings/{finding_id}`

A finding requires a title, claim, and epistemic classification
(`fact`, `interpretation`, `estimate`, `hypothesis`, or `unknown`).
Confidence and support status remain explicit. Optional `evidence_ids` must
refer only to evidence belonging to the same research run. Responses include
linked evidence identifiers.

## Competitors

- `POST /api/v1/projects/{project_id}/research-runs/{run_id}/competitors`
- `GET /api/v1/projects/{project_id}/competitors?run_id=...`
- `GET /api/v1/competitors/{competitor_id}`

Competitor creation verifies that the run belongs to the requested project.
List results are project-scoped and can be filtered by run and status.

## Reports

- `POST /api/v1/research-runs/{run_id}/reports`
- `GET /api/v1/research-runs/{run_id}/reports?limit=20&offset=0`
- `GET /api/v1/reports/{report_id}`

Report creation stores caller-supplied JSON or Markdown content. Supported
statuses are `draft`, `ready`, and `failed`; supported formats are
`json` and `markdown`. No report generation or export is performed here.

All list endpoints use a default page size of 20 and a maximum of 100.
Validation errors return the shared API error format. Missing parent records
return 404; project/run mismatches return 409.
