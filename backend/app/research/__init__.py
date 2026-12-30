"""Research execution, persistence, and normalization helpers."""

from backend.app.research.competitor_repository import (
    create_competitor,
    get_competitor,
    list_competitors,
)
from backend.app.research.evidence_repository import persist_normalized_evidence
from backend.app.research.finding_repository import (
    create_finding,
    get_finding,
    list_findings,
)
from backend.app.research.normalization import (
    IssueCode,
    NormalizationIssue,
    NormalizedResearchRecord,
    RawSourceRecord,
    normalize_record,
)
from backend.app.research.project_repository import create_project, get_project, list_projects
from backend.app.research.report_repository import create_report, get_report, list_reports
from backend.app.research.run_lifecycle import (
    InvalidResearchRunTransition,
    ResearchRunStatus,
    expire_timed_out_run,
    recover_interrupted_run,
    request_run_cancellation,
    retry_research_run,
    transition_research_run,
)
from backend.app.research.run_repository import (
    create_or_get_active_research_run,
    get_active_research_run,
    get_research_run,
)
from backend.app.research.source_registry import (
    EligibilityContext,
    EligibilityReason,
    EligibilityResult,
    EligibilityStatus,
    PermissionStatus,
    SourceOrigin,
    SourceRegistryMetadata,
    evaluate_source_eligibility,
)
from backend.app.research.source_repository import create_source, get_source, list_sources

__all__ = [
    "EligibilityContext",
    "EligibilityReason",
    "EligibilityResult",
    "EligibilityStatus",
    "InvalidResearchRunTransition",
    "IssueCode",
    "NormalizationIssue",
    "NormalizedResearchRecord",
    "RawSourceRecord",
    "PermissionStatus",
    "ResearchRunStatus",
    "SourceOrigin",
    "SourceRegistryMetadata",
    "create_competitor",
    "create_finding",
    "create_or_get_active_research_run",
    "create_project",
    "create_report",
    "create_source",
    "evaluate_source_eligibility",
    "expire_timed_out_run",
    "get_competitor",
    "get_finding",
    "get_active_research_run",
    "get_project",
    "get_research_run",
    "get_report",
    "get_source",
    "list_competitors",
    "list_findings",
    "list_projects",
    "list_reports",
    "list_sources",
    "normalize_record",
    "persist_normalized_evidence",
    "recover_interrupted_run",
    "request_run_cancellation",
    "retry_research_run",
    "transition_research_run",
]
