"""Persist source retrieval attempts and outcomes."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_source_fetch_attempts"
down_revision: str | None = "0004_research_run_reproducibility"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create bounded source retrieval audit records."""
    op.create_table(
        "source_fetch_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("research_run_id", sa.Uuid(), nullable=False),
        sa.Column("adapter_id", sa.String(length=80), nullable=False),
        sa.Column("country_code", sa.String(length=3), nullable=False),
        sa.Column("indicator_code", sa.String(length=64), nullable=False),
        sa.Column("start_year", sa.Integer(), nullable=False),
        sa.Column("end_year", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(length=80), nullable=True),
        sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("request_url", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            (
                "status IN ('started', 'success', 'empty', 'unavailable', "
                "'rate_limited', 'invalid', 'blocked', 'failed')"
            ),
            name="ck_source_fetch_attempts_status",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="ck_source_fetch_attempts_attempt_count"),
        sa.CheckConstraint("result_count >= 0", name="ck_source_fetch_attempts_result_count"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_source_fetch_attempts_source_created",
        "source_fetch_attempts",
        ["source_id", "created_at"],
    )
    op.create_index(
        "ix_source_fetch_attempts_run_created",
        "source_fetch_attempts",
        ["research_run_id", "created_at"],
    )


def downgrade() -> None:
    """Drop source retrieval audit records."""
    op.drop_index("ix_source_fetch_attempts_run_created", table_name="source_fetch_attempts")
    op.drop_index("ix_source_fetch_attempts_source_created", table_name="source_fetch_attempts")
    op.drop_table("source_fetch_attempts")
