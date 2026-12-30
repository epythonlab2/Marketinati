"""Distinguish user-provided material from registered public sources."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_user_provided_evidence"
down_revision: str | None = "0002_research_run_recovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add explicit source origin and allow URL-less user-provided source records."""
    op.add_column(
        "sources",
        sa.Column("source_origin", sa.String(length=24), server_default="public", nullable=False),
    )
    op.alter_column("sources", "canonical_url", existing_type=sa.Text(), nullable=True)
    op.create_check_constraint(
        "ck_sources_origin", "sources", "source_origin IN ('public', 'user_provided')"
    )
    op.create_check_constraint(
        "ck_sources_origin_url",
        "sources",
        "(source_origin = 'public' AND canonical_url IS NOT NULL) OR "
        "(source_origin = 'user_provided' AND canonical_url IS NULL)",
    )


def downgrade() -> None:
    """Restore URL-required public-only source records."""
    op.drop_constraint("ck_sources_origin_url", "sources", type_="check")
    op.drop_constraint("ck_sources_origin", "sources", type_="check")
    op.alter_column("sources", "canonical_url", existing_type=sa.Text(), nullable=False)
    op.drop_column("sources", "source_origin")
