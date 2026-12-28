from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory


def test_alembic_has_one_initial_head() -> None:
    config = Config("alembic.ini")
    script = ScriptDirectory.from_config(config)

    assert script.get_heads() == ["0001_core_schema"]
    revision = script.get_revision("0001_core_schema")
    assert revision is not None
    assert revision.down_revision is None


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


def test_migration_environment_uses_application_metadata_and_settings() -> None:
    environment = Path("migrations/env.py").read_text(encoding="utf-8")

    assert "from backend.app.core.config import get_settings" in environment
    assert "from backend.app.models import Base" in environment
    assert "target_metadata = Base.metadata" in environment
    assert "async_engine_from_config" in environment
