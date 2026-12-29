"""Add durable execution and recovery metadata to research runs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0002_research_run_recovery"
down_revision: str | None = "0001_core_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add durable state, retry, timeout, cancellation, and idempotency fields."""
    op.add_column("research_runs", sa.Column("idempotency_key", sa.String(length=128)))
    op.add_column("research_runs", sa.Column("stage", sa.String(length=80)))
    op.add_column(
        "research_runs",
        sa.Column(
            "progress",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "research_runs",
        sa.Column("retry_count", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "research_runs",
        sa.Column("max_retries", sa.Integer(), server_default="3", nullable=False),
    )
    op.add_column(
        "research_runs",
        sa.Column("timeout_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "research_runs",
        sa.Column("last_retry_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "research_runs",
        sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("research_runs", sa.Column("failure_reason", sa.Text(), nullable=True))

    op.create_check_constraint(
        "ck_research_runs_retry_count_nonnegative", "research_runs", "retry_count >= 0"
    )
    op.create_check_constraint(
        "ck_research_runs_max_retries_nonnegative", "research_runs", "max_retries >= 0"
    )
    op.create_index(
        "uq_research_runs_active_idempotency",
        "research_runs",
        ["project_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text(
            "idempotency_key IS NOT NULL AND status IN ('queued', 'running', 'partial')"
        ),
    )


def downgrade() -> None:
    """Remove the research-run recovery fields and constraints."""
    op.drop_index("uq_research_runs_active_idempotency", table_name="research_runs")
    op.drop_constraint(
        "ck_research_runs_max_retries_nonnegative", "research_runs", type_="check"
    )
    op.drop_constraint(
        "ck_research_runs_retry_count_nonnegative", "research_runs", type_="check"
    )
    for column in (
        "failure_reason",
        "cancel_requested_at",
        "last_retry_at",
        "timeout_at",
        "max_retries",
        "retry_count",
        "progress",
        "stage",
        "idempotency_key",
    ):
        op.drop_column("research_runs", column)
