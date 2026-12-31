"""Wikidata adapter audit persistence model."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from backend.app.models.entities import JSON_DOCUMENT


class WikidataFetchAttempt(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Auditable outcome for one bounded Wikidata query."""

    __tablename__ = "wikidata_fetch_attempts"
    __table_args__ = (
        CheckConstraint(
            (
                "status IN ('started', 'success', 'empty', 'unavailable',"
                "'rate_limited', 'invalid', 'blocked', 'failed')"
            ),
            name="ck_wikidata_fetch_attempts_status",
        ),
        CheckConstraint("request_count >= 0", name="ck_wikidata_fetch_attempts_request_count"),
        CheckConstraint("result_count >= 0", name="ck_wikidata_fetch_attempts_result_count"),
        Index("ix_wikidata_fetch_attempts_source_created", "source_id", "created_at"),
        Index("ix_wikidata_fetch_attempts_run_created", "research_run_id", "created_at"),
    )

    source_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("sources.id", ondelete="RESTRICT"), nullable=False
    )
    research_run_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("research_runs.id", ondelete="RESTRICT"), nullable=False
    )
    search_term: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="started")
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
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
