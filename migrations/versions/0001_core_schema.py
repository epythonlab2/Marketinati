"""Create the initial Marketinati research schema."""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_core_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the core project, research, evidence, and reporting tables."""
    op.create_table(
        "projects",
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("industry", sa.String(length=120), nullable=True),
        sa.Column("geography", sa.String(length=240), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "settings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_projects_status_updated_at", "projects", ["status", "updated_at"])

    op.create_table(
        "research_runs",
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("run_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("query", sa.Text(), nullable=False),
        sa.Column("geography", sa.String(length=240), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("ai_provider", sa.String(length=40), nullable=True),
        sa.Column("ai_model", sa.String(length=160), nullable=True),
        sa.Column("ai_model_version", sa.String(length=120), nullable=True),
        sa.Column(
            "ai_settings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column(
            "recovery_metadata",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'partial', 'completed', 'failed', 'cancelled')",
            name="ck_research_runs_status",
        ),
        sa.CheckConstraint("run_number > 0", name="ck_research_runs_run_number_positive"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "run_number", name="uq_research_runs_project_number"),
    )
    op.create_index(
        "ix_research_runs_project_created", "research_runs", ["project_id", "created_at"]
    )
    op.create_index("ix_research_runs_status_created", "research_runs", ["status", "created_at"])

    op.create_table(
        "sources",
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("canonical_url", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("publisher", sa.String(length=240), nullable=True),
        sa.Column("source_type", sa.String(length=20), nullable=False),
        sa.Column("fetch_status", sa.String(length=20), nullable=False),
        sa.Column(
            "first_seen_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("robots_allowed", sa.Boolean(), nullable=True),
        sa.Column("terms_reviewed", sa.Boolean(), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "source_type IN ('website', 'news', 'government', 'dataset', "
            "'social', 'report', 'other')",
            name="ck_sources_source_type",
        ),
        sa.CheckConstraint(
            "fetch_status IN ('pending', 'success', 'failed', 'blocked')",
            name="ck_sources_fetch_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "canonical_url", name="uq_sources_project_url"),
    )
    op.create_index("ix_sources_project_type", "sources", ["project_id", "source_type"])
    op.create_index("ix_sources_fetch_status", "sources", ["fetch_status"])

    op.create_table(
        "evidence",
        sa.Column("research_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_type", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("locator", sa.Text(), nullable=True),
        sa.Column(
            "captured_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "evidence_type IN ('quote', 'statistic', 'observation', 'dataset_row', 'other')",
            name="ck_evidence_type",
        ),
        sa.ForeignKeyConstraint(
            ["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["source_id"], ["sources.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "research_run_id", "source_id", "content_hash", name="uq_evidence_run_source_hash"
        ),
    )
    op.create_index(
        "ix_evidence_run_captured", "evidence", ["research_run_id", "captured_at"]
    )
    op.create_index("ix_evidence_source_captured", "evidence", ["source_id", "captured_at"])

    op.create_table(
        "findings",
        sa.Column("research_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("claim", sa.Text(), nullable=False),
        sa.Column("classification", sa.String(length=20), nullable=False),
        sa.Column("confidence", sa.String(length=10), nullable=True),
        sa.Column("support_status", sa.String(length=20), nullable=False),
        sa.Column("limitations", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "classification IN ('fact', 'interpretation', 'estimate', 'hypothesis', 'unknown')",
            name="ck_findings_classification",
        ),
        sa.CheckConstraint(
            "confidence IS NULL OR confidence IN ('low', 'medium', 'high')",
            name="ck_findings_confidence",
        ),
        sa.CheckConstraint(
            "support_status IN ('supported', 'partial', 'unsupported')",
            name="ck_findings_support_status",
        ),
        sa.ForeignKeyConstraint(
            ["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_findings_run_classification", "findings", ["research_run_id", "classification"]
    )
    op.create_index("ix_findings_run_support", "findings", ["research_run_id", "support_status"])

    op.create_table(
        "finding_evidence",
        sa.Column("finding_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["evidence_id"], ["evidence.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["finding_id"], ["findings.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("finding_id", "evidence_id"),
    )
    op.create_index("ix_finding_evidence_evidence_id", "finding_evidence", ["evidence_id"])

    op.create_table(
        "competitors",
        sa.Column("project_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("research_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("website_url", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("geography", sa.String(length=240), nullable=True),
        sa.Column("pricing_summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("strengths", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("weaknesses", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'unknown')", name="ck_competitors_status"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_competitors_project_name", "competitors", ["project_id", "name"])
    op.create_index("ix_competitors_run", "competitors", ["research_run_id"])

    op.create_table(
        "reports",
        sa.Column("research_run_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("format", sa.String(length=20), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("status IN ('draft', 'ready', 'failed')", name="ck_reports_status"),
        sa.CheckConstraint("format IN ('json', 'markdown')", name="ck_reports_format"),
        sa.ForeignKeyConstraint(
            ["research_run_id"], ["research_runs.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_run_created", "reports", ["research_run_id", "created_at"])
    op.create_index("ix_reports_status", "reports", ["status"])


def downgrade() -> None:
    """Drop the core schema in dependency-safe reverse order."""
    op.drop_index("ix_reports_status", table_name="reports")
    op.drop_index("ix_reports_run_created", table_name="reports")
    op.drop_table("reports")

    op.drop_index("ix_competitors_run", table_name="competitors")
    op.drop_index("ix_competitors_project_name", table_name="competitors")
    op.drop_table("competitors")

    op.drop_index("ix_finding_evidence_evidence_id", table_name="finding_evidence")
    op.drop_table("finding_evidence")

    op.drop_index("ix_findings_run_support", table_name="findings")
    op.drop_index("ix_findings_run_classification", table_name="findings")
    op.drop_table("findings")

    op.drop_index("ix_evidence_source_captured", table_name="evidence")
    op.drop_index("ix_evidence_run_captured", table_name="evidence")
    op.drop_table("evidence")

    op.drop_index("ix_sources_fetch_status", table_name="sources")
    op.drop_index("ix_sources_project_type", table_name="sources")
    op.drop_table("sources")

    op.drop_index("ix_research_runs_status_created", table_name="research_runs")
    op.drop_index("ix_research_runs_project_created", table_name="research_runs")
    op.drop_table("research_runs")

    op.drop_index("ix_projects_status_updated_at", table_name="projects")
    op.drop_table("projects")
