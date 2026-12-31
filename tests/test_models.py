from sqlalchemy import CheckConstraint, UniqueConstraint, inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateTable

from backend.app.models import (
    Base,
    Competitor,
    Evidence,
    Finding,
    Project,
    Report,
    ResearchRun,
    Source,
)


def test_all_core_entities_are_registered() -> None:
    expected = {
        "projects",
        "research_runs",
        "sources",
        "evidence",
        "findings",
        "finding_evidence",
        "competitors",
        "reports",
        "source_fetch_attempts",
        "wikidata_fetch_attempts",
    }

    assert set(Base.metadata.tables) == expected


def test_model_relationships_are_configured() -> None:
    configure_mappers()

    assert "research_runs" in inspect(Project).relationships
    assert "project" in inspect(ResearchRun).relationships
    assert "source" in inspect(Evidence).relationships
    assert "evidence_items" in inspect(Finding).relationships
    assert "research_run" in inspect(Competitor).relationships
    assert "research_run" in inspect(Report).relationships


def test_research_runs_are_unique_per_project_and_number() -> None:
    constraints = ResearchRun.__table__.constraints

    assert any(
        isinstance(constraint, UniqueConstraint)
        and {column.name for column in constraint.columns} == {"project_id", "run_number"}
        for constraint in constraints
    )


def test_source_urls_are_unique_within_a_project() -> None:
    constraints = Source.__table__.constraints

    assert any(
        isinstance(constraint, UniqueConstraint)
        and {column.name for column in constraint.columns} == {"project_id", "canonical_url"}
        for constraint in constraints
    )


def test_evidence_requires_source_and_collection_timestamp() -> None:
    columns = Evidence.__table__.columns

    assert columns["source_id"].nullable is False
    assert columns["research_run_id"].nullable is False
    assert columns["captured_at"].nullable is False
    assert columns["content_hash"].nullable is False


def test_provenance_foreign_keys_restrict_parent_deletion() -> None:
    for model, column_name in (
        (ResearchRun, "project_id"),
        (Source, "project_id"),
        (Evidence, "source_id"),
        (Evidence, "research_run_id"),
        (Finding, "research_run_id"),
        (Report, "research_run_id"),
    ):
        foreign_key = next(iter(model.__table__.c[column_name].foreign_keys))
        assert foreign_key.ondelete == "RESTRICT"


def test_findings_have_explicit_evidence_support_classification() -> None:
    constraints = [
        constraint
        for constraint in Finding.__table__.constraints
        if isinstance(constraint, CheckConstraint)
    ]
    sql = " ".join(str(constraint.sqltext) for constraint in constraints)

    assert "classification" in sql
    assert "support_status" in sql
    assert Finding.__table__.c.support_status.nullable is False


def test_json_fields_compile_to_postgresql_jsonb() -> None:
    statement = str(CreateTable(Project.__table__).compile(dialect=postgresql.dialect()))

    assert "JSONB" in statement
    assert Project.__table__.c.settings.nullable is False
    assert ResearchRun.__table__.c.recovery_metadata.nullable is False
    assert ResearchRun.__table__.c.ai_settings.nullable is False


def test_no_account_or_user_tables_are_introduced() -> None:
    assert not any(
        name in Base.metadata.tables for name in ("users", "accounts", "profiles", "roles")
    )


def test_model_defaults_are_python_serialization_safe() -> None:
    assert Project.__table__.c.id.type.python_type.__name__ == "UUID"
    assert Project.__table__.c.settings.default.arg.__name__ == "dict"
    assert Competitor.__table__.c.strengths.default.arg.__name__ == "list"
    assert Report.__table__.c.content.default.arg.__name__ == "dict"


def test_research_runs_record_provider_and_model_provenance() -> None:
    columns = ResearchRun.__table__.columns

    assert columns["ai_provider"].nullable is True
    assert columns["ai_model"].nullable is True
    assert columns["ai_model_version"].nullable is True
    assert columns["ai_settings"].nullable is False
    assert columns["ai_settings"].default.arg.__name__ == "dict"


def test_research_runs_have_durable_recovery_metadata() -> None:
    columns = ResearchRun.__table__.columns
    for name in (
        "idempotency_key",
        "stage",
        "progress",
        "retry_count",
        "max_retries",
        "timeout_at",
        "last_retry_at",
        "cancel_requested_at",
        "failure_reason",
    ):
        assert name in columns

    assert columns["progress"].nullable is False
    assert columns["progress"].default.arg.__name__ == "dict"
    assert columns["retry_count"].default.arg == 0
    assert columns["max_retries"].default.arg == 3

    idempotency_index = next(
        index
        for index in ResearchRun.__table__.indexes
        if index.name == "uq_research_runs_active_idempotency"
    )
    assert idempotency_index.unique is True
    predicate = str(idempotency_index.dialect_options["postgresql"]["where"])
    assert "queued" in predicate
    assert "running" in predicate
    assert "partial" in predicate
