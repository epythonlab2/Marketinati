"""Core persistence models for Marketinati research workflows."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin

JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")

finding_evidence = Table(
    "finding_evidence",
    Base.metadata,
    Column(
        "finding_id",
        Uuid(as_uuid=True),
        ForeignKey("findings.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "evidence_id",
        Uuid(as_uuid=True),
        ForeignKey("evidence.id", ondelete="RESTRICT"),
        primary_key=True,
    ),
    Index("ix_finding_evidence_evidence_id", "evidence_id"),
)


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A saved market research subject and its target geography."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'archived')", name="ck_projects_status"),
        Index("ix_projects_status_updated_at", "status", "updated_at"),
    )

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(String(120))
    geography: Mapped[str | None] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    settings: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)

    research_runs: Mapped[list[ResearchRun]] = relationship(
        back_populates="project", passive_deletes="all", order_by="ResearchRun.created_at"
    )
    sources: Mapped[list[Source]] = relationship(back_populates="project", passive_deletes="all")
    competitors: Mapped[list[Competitor]] = relationship(
        back_populates="project", passive_deletes="all"
    )


class ResearchRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An execution of research for one project, retained as historical data."""

    __tablename__ = "research_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'partial', 'completed', 'failed', 'cancelled')",
            name="ck_research_runs_status",
        ),
        CheckConstraint("run_number > 0", name="ck_research_runs_run_number_positive"),
        UniqueConstraint("project_id", "run_number", name="uq_research_runs_project_number"),
        Index("ix_research_runs_project_created", "project_id", "created_at"),
        CheckConstraint("retry_count >= 0", name="ck_research_runs_retry_count_nonnegative"),
        CheckConstraint("max_retries >= 0", name="ck_research_runs_max_retries_nonnegative"),
        Index("ix_research_runs_status_created", "status", "created_at"),
        Index(
            "uq_research_runs_active_idempotency",
            "project_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text(
                "idempotency_key IS NOT NULL AND status IN ('queued', 'running', 'partial')"
            ),
        ),
    )

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    run_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued")
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    query: Mapped[str] = mapped_column(Text, nullable=False)
    stage: Mapped[str | None] = mapped_column(String(80))
    progress: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    timeout_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    geography: Mapped[str | None] = mapped_column(String(240))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    ai_provider: Mapped[str | None] = mapped_column(String(40))
    ai_model: Mapped[str | None] = mapped_column(String(160))
    ai_model_version: Mapped[str | None] = mapped_column(String(120))
    ai_settings: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    recovery_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )
    reproducibility_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT,
        nullable=False,
        default=lambda: {"schema_version": 0, "status": "legacy_unknown"},
    )

    project: Mapped[Project] = relationship(back_populates="research_runs")
    evidence_items: Mapped[list[Evidence]] = relationship(
        back_populates="research_run", passive_deletes="all"
    )
    findings: Mapped[list[Finding]] = relationship(
        back_populates="research_run", passive_deletes="all"
    )
    competitors: Mapped[list[Competitor]] = relationship(
        back_populates="research_run", passive_deletes="all"
    )
    reports: Mapped[list[Report]] = relationship(
        back_populates="research_run", passive_deletes="all"
    )


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A permitted public source registered for a project."""

    __tablename__ = "sources"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('website', 'news', 'government', 'dataset', "
            "'social', 'report', 'other')",
            name="ck_sources_source_type",
        ),
        CheckConstraint(
            "fetch_status IN ('pending', 'success', 'failed', 'blocked')",
            name="ck_sources_fetch_status",
        ),
        UniqueConstraint("project_id", "canonical_url", name="uq_sources_project_url"),
        CheckConstraint("source_origin IN ('public', 'user_provided')", name="ck_sources_origin"),
        CheckConstraint(
            (
                "(source_origin = 'public' AND canonical_url IS NOT NULL) "
                "OR (source_origin = 'user_provided' AND canonical_url IS NULL)"
            ),
            name="ck_sources_origin_url",
        ),
        Index("ix_sources_project_type", "project_id", "source_type"),
        Index("ix_sources_fetch_status", "fetch_status"),
    )

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    canonical_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_origin: Mapped[str] = mapped_column(String(24), nullable=False, default="public")
    title: Mapped[str | None] = mapped_column(Text)
    publisher: Mapped[str | None] = mapped_column(String(240))
    source_type: Mapped[str] = mapped_column(String(20), nullable=False, default="website")
    fetch_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_http_status: Mapped[int | None] = mapped_column(Integer)
    robots_allowed: Mapped[bool | None]
    terms_reviewed: Mapped[bool] = mapped_column(nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )

    project: Mapped[Project] = relationship(back_populates="sources")
    evidence_items: Mapped[list[Evidence]] = relationship(
        back_populates="source", passive_deletes="all"
    )


class SourceFetchAttempt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Auditable outcome for one bounded source retrieval operation."""

    __tablename__ = "source_fetch_attempts"
    __table_args__ = (
        CheckConstraint(
            "status IN ('started', 'success', 'empty', 'unavailable', 'rate_limited', "
            "'invalid', 'blocked', 'failed')",
            name="ck_source_fetch_attempts_status",
        ),
        CheckConstraint("attempt_count >= 0", name="ck_source_fetch_attempts_attempt_count"),
        CheckConstraint("result_count >= 0", name="ck_source_fetch_attempts_result_count"),
        Index("ix_source_fetch_attempts_source_created", "source_id", "created_at"),
        Index("ix_source_fetch_attempts_run_created", "research_run_id", "created_at"),
    )

    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    adapter_id: Mapped[str] = mapped_column(String(80), nullable=False)
    country_code: Mapped[str] = mapped_column(String(3), nullable=False)
    indicator_code: Mapped[str] = mapped_column(String(64), nullable=False)
    start_year: Mapped[int] = mapped_column(Integer, nullable=False)
    end_year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="started")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(80))
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    request_url: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )


class Evidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A captured source excerpt or data point with collection provenance."""

    __tablename__ = "evidence"
    __table_args__ = (
        CheckConstraint(
            "evidence_type IN ('quote', 'statistic', 'observation', 'dataset_row', 'other')",
            name="ck_evidence_type",
        ),
        UniqueConstraint(
            "research_run_id", "source_id", "content_hash", name="uq_evidence_run_source_hash"
        ),
        Index("ix_evidence_run_captured", "research_run_id", "captured_at"),
        Index("ix_evidence_source_captured", "source_id", "captured_at"),
    )

    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    evidence_type: Mapped[str] = mapped_column(String(20), nullable=False, default="observation")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    locator: Mapped[str | None] = mapped_column(Text)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )

    research_run: Mapped[ResearchRun] = relationship(back_populates="evidence_items")
    source: Mapped[Source] = relationship(back_populates="evidence_items")
    findings: Mapped[list[Finding]] = relationship(
        secondary="finding_evidence", back_populates="evidence_items", passive_deletes="all"
    )


class Finding(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A research claim with explicit epistemic classification and confidence."""

    __tablename__ = "findings"
    __table_args__ = (
        CheckConstraint(
            "classification IN ('fact', 'interpretation', 'estimate', 'hypothesis', 'unknown')",
            name="ck_findings_classification",
        ),
        CheckConstraint(
            "confidence IS NULL OR confidence IN ('low', 'medium', 'high')",
            name="ck_findings_confidence",
        ),
        CheckConstraint(
            "support_status IN ('supported', 'partial', 'unsupported')",
            name="ck_findings_support_status",
        ),
        Index("ix_findings_run_classification", "research_run_id", "classification"),
        Index("ix_findings_run_support", "research_run_id", "support_status"),
    )

    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    classification: Mapped[str] = mapped_column(String(20), nullable=False)
    confidence: Mapped[str | None] = mapped_column(String(10))
    support_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unsupported")
    limitations: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )

    research_run: Mapped[ResearchRun] = relationship(back_populates="findings")
    evidence_items: Mapped[list[Evidence]] = relationship(
        secondary="finding_evidence", back_populates="findings"
    )


class Competitor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A competitor observation associated with a project and research run."""

    __tablename__ = "competitors"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'inactive', 'unknown')", name="ck_competitors_status"
        ),
        Index("ix_competitors_project_name", "project_id", "name"),
        Index("ix_competitors_run", "research_run_id"),
    )

    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), nullable=False
    )
    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    website_url: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    geography: Mapped[str | None] = mapped_column(String(240))
    pricing_summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="unknown")
    strengths: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    weaknesses: Mapped[list[str]] = mapped_column(JSON_DOCUMENT, nullable=False, default=list)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON_DOCUMENT, nullable=False, default=dict
    )

    project: Mapped[Project] = relationship(back_populates="competitors")
    research_run: Mapped[ResearchRun] = relationship(back_populates="competitors")


class Report(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A structured report generated from one historical research run."""

    __tablename__ = "reports"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'ready', 'failed')", name="ck_reports_status"),
        CheckConstraint("format IN ('json', 'markdown')", name="ck_reports_format"),
        Index("ix_reports_run_created", "research_run_id", "created_at"),
        Index("ix_reports_status", "status"),
    )

    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="draft")
    format: Mapped[str] = mapped_column(String(20), nullable=False, default="json")
    content: Mapped[dict[str, Any]] = mapped_column(JSON_DOCUMENT, nullable=False, default=dict)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    research_run: Mapped[ResearchRun] = relationship(back_populates="reports")
