"""Persist Wikidata retrieval attempts."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_wikidata_fetch_attempts"
down_revision: str | None = "0005_source_fetch_attempts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "wikidata_fetch_attempts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("research_run_id", sa.Uuid(), nullable=False),
        sa.Column("search_term", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="started"),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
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
            name="ck_wikidata_fetch_attempts_status",
        ),
        sa.CheckConstraint("request_count >= 0", name="ck_wikidata_fetch_attempts_request_count"),
        sa.CheckConstraint("result_count >= 0", name="ck_wikidata_fetch_attempts_result_count"),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_wikidata_fetch_attempts_source_created",
        "wikidata_fetch_attempts",
        ["source_id", "created_at"],
    )
    op.create_index(
        "ix_wikidata_fetch_attempts_run_created",
        "wikidata_fetch_attempts",
        ["research_run_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_wikidata_fetch_attempts_run_created", table_name="wikidata_fetch_attempts")
    op.drop_index("ix_wikidata_fetch_attempts_source_created", table_name="wikidata_fetch_attempts")
    op.drop_table("wikidata_fetch_attempts")
