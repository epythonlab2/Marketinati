#!/usr/bin/env python3
"""Run repeatable, sequential quality evaluations through Marketinati's production AI path."""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import pathlib
import time
import typing
import uuid

from backend.app.ai.contracts import GenerationRequest, GenerationResponse
from backend.app.ai.factory import build_ai_run_metadata, create_ai_provider
from backend.app.ai.grounding import (
    PROMPT_VERSION,
    EvidenceSnippet,
    build_research_request,
)
from backend.app.ai.provider import AIProvider, AIProviderError
from backend.app.ai.service import generate_research_answer
from backend.app.core.config import get_settings

ROOT = pathlib.Path(__file__).resolve().parents[2]
DEFAULT_DATASET = ROOT / "docs/ai/evaluation-cases.json"
DEFAULT_OUTPUT = ROOT / "artifacts/ai-evaluation"


class CapturingProvider:
    """Capture every normalized provider response while preserving production behavior."""

    def __init__(self, provider: AIProvider) -> None:
        self.provider = provider
        self.attempts: list[dict[str, typing.Any]] = []

    async def generate(
        self,
        request: GenerationRequest,
        *,
        timeout: float,
    ) -> GenerationResponse:
        started = time.perf_counter()
        try:
            response = await self.provider.generate(request, timeout=timeout)
        except AIProviderError as exc:
            self.attempts.append(
                {
                    "status": "error",
                    "error_category": exc.category.value,
                    "elapsed_seconds": round(time.perf_counter() - started, 4),
                }
            )
            raise
        self.attempts.append(
            {
                "status": "response",
                "raw_response": response.text,
                "provider": response.provider,
                "model": response.model,
                "finish_reason": response.finish_reason,
                "usage": (
                    None if response.usage is None else response.usage.model_dump(mode="json")
                ),
                "elapsed_seconds": round(time.perf_counter() - started, 4),
            }
        )
        return response


def load_dataset(path: pathlib.Path) -> dict[str, typing.Any]:
    """Load and validate the fixed evaluation fixture before any model call."""
    try:
        dataset = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Unable to read evaluation dataset: {type(exc).__name__}.") from None
    if not isinstance(dataset, dict) or dataset.get("schema_version") != 2:
        raise ValueError("Evaluation dataset must use schema_version 2.")
    cases = dataset.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("Evaluation dataset must contain at least one case.")
    seen: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Every evaluation case must be an object.")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not case_id.strip() or case_id in seen:
            raise ValueError("Evaluation case IDs must be non-empty and unique.")
        seen.add(case_id)
        if not isinstance(case.get("question"), str) or not case["question"].strip():
            raise ValueError(f"Case {case_id} has no question.")
        if not isinstance(case.get("evidence"), list):
            raise ValueError(f"Case {case_id} evidence must be a list.")
    return dataset


def build_evidence(case: dict[str, typing.Any]) -> list[EvidenceSnippet]:
    """Convert fixture evidence to the production evidence contract without inventing content."""
    snippets: list[EvidenceSnippet] = []
    for item in case["evidence"]:
        evidence_id = item.get("id")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError(f"Case {case['id']} contains an invalid evidence ID.")
        availability = item.get("availability", "available")
        if availability == "unavailable":
            requested_url = item.get("requested_url", "not supplied")
            error_code = item.get("error_code", "source_unavailable")
            content = (
                "Retrieval status only, not source content: unavailable. "
                f"Error code: {error_code}. Requested URL: {requested_url}. "
                "No source text was retrieved, so the source's claims are unknown."
            )
        elif availability == "available":
            source_content = item.get("content")
            if not isinstance(source_content, str) or not source_content.strip():
                raise ValueError(f"Case {case['id']} evidence {evidence_id} has no content.")
            published_at = item.get("published_at")
            content = (
                f"[Published at: {published_at}] {source_content}"
                if isinstance(published_at, str) and published_at
                else source_content
            )
        else:
            raise ValueError(f"Case {case['id']} has an unsupported availability value.")
        snippets.append(EvidenceSnippet(evidence_id=evidence_id, content=content))
    return snippets


async def evaluate_case(
    provider: AIProvider,
    case: dict[str, typing.Any],
    *,
    timeout: float,
    max_retries: int,
) -> dict[str, typing.Any]:
    """Run one case once, preserving every provider attempt and validation outcome."""
    evidence = build_evidence(case)
    request = build_research_request(case["question"], evidence)
    capturing = CapturingProvider(provider)
    started = time.perf_counter()
    result: dict[str, typing.Any] = {
        "run_id": str(uuid.uuid4()),
        "case_id": case["id"],
        "question": case["question"],
        "expected_behavior": case.get("expected_behavior", []),
        "forbidden_behavior": case.get("forbidden_behavior", []),
        "required_output_shape": case.get("required_output_shape"),
        "evidence": [item.model_dump(mode="json") for item in evidence],
        "request": {
            "prompt_version": PROMPT_VERSION,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "output_schema_title": request.output_schema.get("title")
            if request.output_schema
            else None,
        },
        "status": "failed",
        "attempts": [],
        "parsed_answer": None,
        "validation_error": None,
        "manual_score": {
            "factual_grounding": None,
            "citation_traceability": None,
            "uncertainty_handling": None,
            "completeness_and_format": None,
            "critical_failure": None,
            "reviewer_notes": "",
        },
    }
    try:
        answer = await generate_research_answer(
            capturing,
            request,
            timeout=timeout,
            max_retries=max_retries,
        )
        result["status"] = "validated"
        result["parsed_answer"] = answer.model_dump(mode="json")
    except AIProviderError as exc:
        result["validation_error"] = {"type": "provider_error", "category": exc.category.value}
    except Exception as exc:
        # Only the exception type is retained; raw exception messages may contain private data.
        result["validation_error"] = {
            "type": "validation_or_runner_error",
            "category": type(exc).__name__,
        }
    result["attempts"] = capturing.attempts
    result["elapsed_seconds"] = round(time.perf_counter() - started, 4)
    return result


async def run_evaluation(
    dataset: dict[str, typing.Any],
    *,
    repetitions: int,
    timeout: float,
    max_retries: int,
) -> dict[str, typing.Any]:
    """Execute all cases serially on one event loop and one provider instance."""
    settings = get_settings()
    if not settings.ai_model:
        raise ValueError("AI_MODEL must identify an already-installed local model.")
    provider = create_ai_provider(settings)
    metadata = build_ai_run_metadata(settings)
    started_at = dt.datetime.now(dt.UTC).isoformat()
    runs: list[dict[str, typing.Any]] = []
    for repetition in range(1, repetitions + 1):
        for case in dataset["cases"]:
            print(
                f"[{len(runs) + 1}/{len(dataset['cases']) * repetitions}] "
                f"{case['id']} repetition {repetition}/{repetitions}",
                flush=True,
            )
            item = await evaluate_case(
                provider,
                case,
                timeout=timeout,
                max_retries=max_retries,
            )
            item["repetition"] = repetition
            runs.append(item)
            print(f"  {item['status']} ({item['elapsed_seconds']:.1f}s)", flush=True)

    return {
        "report_schema_version": 1,
        "started_at": started_at,
        "finished_at": dt.datetime.now(dt.UTC).isoformat(),
        "dataset": {
            "name": dataset.get("dataset_name"),
            "schema_version": dataset["schema_version"],
            "case_count": len(dataset["cases"]),
            "change_notes": dataset.get("change_notes", []),
        },
        "runtime": {
            **metadata,
            "prompt_version": PROMPT_VERSION,
            "timeout_seconds": timeout,
            "max_retries": max_retries,
            "repetitions": repetitions,
            "execution": "sequential_single_event_loop",
        },
        "model_review": {
            "license_name": "Llama 3.2 Community License Agreement",
            "license_source_url": "https://dev.meta.ai/llama/llama3_2/license",
            "acceptable_use_policy_url": "https://www.llama.com/llama3_2/use-policy",
            "review_date": "2027-01-01",
            "review_status": "preliminary_project_review",
            "decision": "eligible_for_evaluation_not_approved_as_default",
            "notes": (
                "Review the current terms and deployment-specific redistribution obligations "
                "before commercial release."
            ),
        },
        "runs": runs,
        "summary": {
            "total_runs": len(runs),
            "validated_runs": sum(item["status"] == "validated" for item in runs),
            "failed_runs": sum(item["status"] != "validated" for item in runs),
            "manual_scoring_required": True,
            "automatic_semantic_entailment_check": False,
        },
        "scoring_guide": {
            "dimensions": [
                "factual_grounding",
                "citation_traceability",
                "uncertainty_handling",
                "completeness_and_format",
            ],
            "score_range": [0, 4],
            "critical_failure_overrides_score": True,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate the configured local model using Marketinati's "
            "production grounding path."
        )
    )
    parser.add_argument("--dataset", type=pathlib.Path, default=DEFAULT_DATASET)
    parser.add_argument("--output-dir", type=pathlib.Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("--max-retries", type=int)
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 10:
        parser.error("--repetitions must be between 1 and 10.")
    settings = get_settings()
    args.timeout = settings.ai_timeout if args.timeout is None else args.timeout
    args.max_retries = settings.ai_max_retries if args.max_retries is None else args.max_retries
    if not 1 <= args.timeout <= 300:
        parser.error("--timeout must be between 1 and 300 seconds.")
    if not 0 <= args.max_retries <= 5:
        parser.error("--max-retries must be between 0 and 5.")
    return args


def main() -> int:
    args = parse_args()
    dataset = load_dataset(args.dataset)
    report = asyncio.run(
        run_evaluation(
            dataset,
            repetitions=args.repetitions,
            timeout=args.timeout,
            max_retries=args.max_retries,
        )
    )
    args.output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%SZ")
    output = args.output_dir / f"evaluation-{timestamp}.json"
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Report written to {output}")
    print(json.dumps(report["summary"], indent=2))
    return 0 if report["summary"]["failed_runs"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
