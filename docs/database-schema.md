# Marketinati database schema

The initial domain schema is designed for a local-first, single-user PostgreSQL
application. It intentionally contains no user, account, profile, or role tables.

## Entity relationship diagram

```mermaid
erDiagram
    PROJECTS ||--o{ RESEARCH_RUNS : has
    PROJECTS ||--o{ SOURCES : registers
    PROJECTS ||--o{ COMPETITORS : observes
    RESEARCH_RUNS ||--o{ EVIDENCE : collects
    SOURCES ||--o{ EVIDENCE : originates
    RESEARCH_RUNS ||--o{ FINDINGS : produces
    FINDINGS ||--o{ FINDING_EVIDENCE : cites
    EVIDENCE ||--o{ FINDING_EVIDENCE : supports
    RESEARCH_RUNS ||--o{ COMPETITORS : discovers
    RESEARCH_RUNS ||--o{ REPORTS : generates

    PROJECTS {
        uuid id PK
        string name
        string status
        json settings
        timestamptz created_at
        timestamptz updated_at
    }
    RESEARCH_RUNS {
        uuid id PK
        uuid project_id FK
        int run_number
        string status
        text query
        string ai_provider
        string ai_model
        string ai_model_version
        json ai_settings
        json recovery_metadata
        timestamptz created_at
        timestamptz updated_at
    }
    SOURCES {
        uuid id PK
        uuid project_id FK
        text canonical_url
        string source_type
        string fetch_status
        timestamptz first_seen_at
        timestamptz last_fetched_at
    }
    EVIDENCE {
        uuid id PK
        uuid research_run_id FK
        uuid source_id FK
        string evidence_type
        text content
        string content_hash
        timestamptz captured_at
    }
    FINDINGS {
        uuid id PK
        uuid research_run_id FK
        text claim
        string classification
        string confidence
        string support_status
    }
    FINDING_EVIDENCE {
        uuid finding_id FK
        uuid evidence_id FK
    }
    COMPETITORS {
        uuid id PK
        uuid project_id FK
        uuid research_run_id FK
        string name
        string status
    }
    REPORTS {
        uuid id PK
        uuid research_run_id FK
        string title
        string status
        string format
        json content
    }
```

## Entity responsibilities

- **Project:** saved research subject, industry, target geography, and project settings.
- **ResearchRun:** one execution of a project's research query. A unique per-project
  run number and timestamps preserve the history of repeated research. Provider,
  model, optional model version, and non-secret generation settings are recorded
  per run so results remain reproducible when the AI backend changes. Never store
  API keys or other secrets in this metadata.
- **Source:** a project-level registry entry for a public source, including canonical
  URL, publisher, source type, retrieval state, and permission-review metadata.
- **Evidence:** a captured excerpt, statistic, observation, or dataset row. It always
  references both its originating source and the run that collected it, and records
  collection time, content hash, and optional locator.
- **Finding:** a claim produced by a run. Classification distinguishes fact,
  interpretation, estimate, hypothesis, and unknown. Confidence and support status
  are explicit rather than inferred from generated prose.
- **FindingEvidence:** many-to-many citations connecting findings to supporting
  evidence. A finding can have multiple supporting evidence items.
- **Competitor:** a competitor observation tied to both a project and the run that
  discovered or refreshed it.
- **Report:** a JSON or Markdown report associated with a specific research run.

## Integrity and retention rules

- Primary identifiers are UUIDs. Created/updated timestamps are timezone-aware.
- JSON fields store structured metadata and report payloads; they do not replace
  normalized foreign-key relationships.
- A project URL is unique within its project. A run number is unique within its project.
- Evidence is deduplicated within a run/source pair by content hash.
- Status and classification values are constrained in the database.
- Foreign keys use restrictive deletion for projects, runs, sources, and evidence.
  Historical records cannot be silently removed by deleting a parent.
- Evidence-to-finding association rows are removed with their finding, while evidence
  itself remains protected by restrictive references.
- The application must validate that a competitor's project matches the project
  owning its research run; the initial schema stores both identifiers for efficient
  project and run queries.
- Support status is explicit. Application logic must not mark a finding as supported
  unless at least one linked evidence item exists. Database constraints cannot enforce
  the existence of rows in a many-to-many association.

## Scope notes

The schema does not add accounts, users, collaboration, billing, vector embeddings,
or background queue infrastructure. Research-run state and recovery metadata are
persisted here; execution and recovery behavior are implemented in later Phase 03
issues. Sources must still be collected only where public access and applicable
site policies permit it.
