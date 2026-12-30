"""Research execution, persistence, and normalization helpers."""

from backend.app.research.evidence_repository import persist_normalized_evidence
from backend.app.research.normalization import (
    IssueCode,
    NormalizationIssue,
    NormalizedResearchRecord,
    RawSourceRecord,
    normalize_record,
)
from backend.app.research.project_repository import create_project, get_project, list_projects
from backend.app.research.run_lifecycle import (
    InvalidResearchRunTransition,
    ResearchRunStatus,
    expire_timed_out_run,
    recover_interrupted_run,
    request_run_cancellation,
    retry_research_run,
    transition_research_run,
)
from backend.app.research.source_repository import create_source, get_source, list_sources

__all__ = [
    "InvalidResearchRunTransition",
    "IssueCode",
    "NormalizationIssue",
    "NormalizedResearchRecord",
    "RawSourceRecord",
    "ResearchRunStatus",
    "create_project",
    "create_source",
    "expire_timed_out_run",
    "get_project",
    "get_source",
    "list_projects",
    "list_sources",
    "normalize_record",
    "persist_normalized_evidence",
    "recover_interrupted_run",
    "request_run_cancellation",
    "retry_research_run",
    "transition_research_run",
]
