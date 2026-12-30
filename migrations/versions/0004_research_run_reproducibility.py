"""Persist versioned research-run reproducibility snapshots."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_research_run_reproducibility"
down_revision: str | None = "0003_user_provided_evidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add a legacy-safe snapshot for historical runs."""
    op.add_column(
        "research_runs",
        sa.Column(
            "reproducibility_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text(
                """'{"schema_version": 0, "status": "legacy_unknown"}'::jsonb"""
            ),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Remove reproducibility snapshots without changing other run metadata."""
    op.drop_column("research_runs", "reproducibility_snapshot")
