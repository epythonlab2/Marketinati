from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_has_one_initial_head() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0006_wikidata_fetch_attempts"]
    revision = script.get_revision("0005_source_fetch_attempts")
    assert revision is not None
    assert revision.down_revision == "0004_research_run_reproducibility"


def test_initial_migration_covers_all_core_tables() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)
    revision = script.get_revision("0001_core_schema")

    assert revision is not None
    migration_source = Path(revision.path).read_text(encoding="utf-8")

    for table_name in (
        "projects",
        "research_runs",
        "sources",
        "evidence",
        "findings",
        "finding_evidence",
        "competitors",
        "reports",
    ):
        assert f'"{table_name}"' in migration_source


def test_source_fetch_attempt_migration_adds_audit_table() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)
    revision = script.get_revision("0005_source_fetch_attempts")

    assert revision is not None
    assert revision.down_revision == "0004_research_run_reproducibility"
    migration_source = Path(revision.path).read_text(encoding="utf-8")
    assert '"source_fetch_attempts"' in migration_source
    assert "ck_source_fetch_attempts_status" in migration_source


def test_migration_environment_uses_application_metadata_and_settings() -> None:
    environment = Path("migrations/env.py").read_text(encoding="utf-8")

    assert "from backend.app.core.config import get_settings" in environment
    assert "from backend.app.models import Base" in environment
    assert "target_metadata = Base.metadata" in environment
    assert "async_engine_from_config" in environment


def test_research_run_recovery_migration_adds_execution_guards() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)
    revision = script.get_revision("0002_research_run_recovery")

    assert revision is not None
    migration_source = Path(revision.path).read_text(encoding="utf-8")

    for field in (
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
        assert f'"{field}"' in migration_source
    assert "uq_research_runs_active_idempotency" in migration_source
    assert "ck_research_runs_retry_count_nonnegative" in migration_source


def test_reproducibility_migration_remains_in_history() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)
    revision = script.get_revision("0004_research_run_reproducibility")

    assert revision is not None
    assert revision.down_revision == "0003_user_provided_evidence"
    migration_source = Path(revision.path).read_text(encoding="utf-8")
    assert '"reproducibility_snapshot"' in migration_source
    assert "legacy_unknown" in migration_source
