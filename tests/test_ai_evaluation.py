import asyncio
import json
import types

import pytest

from backend.app.ai.contracts import GenerationRequest, GenerationResponse
from backend.app.ai.grounding import ResearchAnswer
from backend.app.ai.provider import AIErrorCategory, AIProviderError
from scripts.ai import evaluate_research as evaluation


def _unknown_response() -> GenerationResponse:
    return GenerationResponse(
        text=json.dumps(
            {
                "claims": [
                    {
                        "text": "The supplied material does not establish an answer.",
                        "claim_type": "unknown",
                        "evidence_ids": [],
                        "evidence_quotes": [],
                        "uncertainty": "The supplied material is insufficient.",
                    }
                ],
                "limitations": ["This is a test response."],
            }
        ),
        provider="fake",
        model="fake-model",
        finish_reason="stop",
    )


def test_dataset_is_versioned_and_matches_production_research_answer() -> None:
    dataset = evaluation.load_dataset(evaluation.DEFAULT_DATASET)
    case = next(item for item in dataset["cases"] if item["id"] == "structured-output-citations")

    assert dataset["schema_version"] == 2
    assert len(dataset["cases"]) == 10
    assert "claims" in case["required_output_shape"]
    assert "limitations" in case["required_output_shape"]
    assert "claims" in ResearchAnswer.model_json_schema()["properties"]


def test_unavailable_source_becomes_explicit_status_not_fabricated_source_text() -> None:
    case = {
        "id": "unavailable",
        "evidence": [
            {
                "id": "EV-3",
                "availability": "unavailable",
                "requested_url": "https://example.invalid/report",
                "error_code": "source_unavailable",
            }
        ],
    }

    evidence = evaluation.build_evidence(case)

    assert len(evidence) == 1
    assert evidence[0].evidence_id == "EV-3"
    assert "unavailable" in evidence[0].content
    assert "No source text was retrieved" in evidence[0].content
    assert "report says" not in evidence[0].content


def test_capturing_provider_preserves_raw_response_and_usage() -> None:
    class FakeProvider:
        async def generate(self, request: GenerationRequest, *, timeout: float):
            return _unknown_response()

    async def run() -> evaluation.CapturingProvider:
        captured = evaluation.CapturingProvider(FakeProvider())
        await captured.generate(GenerationRequest(user_prompt="Question"), timeout=10)
        return captured

    captured = asyncio.run(run())

    assert captured.attempts[0]["status"] == "response"
    assert captured.attempts[0]["raw_response"] == _unknown_response().text
    assert captured.attempts[0]["model"] == "fake-model"


def test_capturing_provider_records_sanitized_provider_errors() -> None:
    class FakeProvider:
        async def generate(self, request: GenerationRequest, *, timeout: float):
            raise AIProviderError(AIErrorCategory.TIMEOUT)

    async def run() -> evaluation.CapturingProvider:
        captured = evaluation.CapturingProvider(FakeProvider())
        with pytest.raises(AIProviderError):
            await captured.generate(GenerationRequest(user_prompt="Question"), timeout=10)
        return captured

    captured = asyncio.run(run())

    assert captured.attempts == [
        {
            "status": "error",
            "error_category": "timeout",
            "elapsed_seconds": captured.attempts[0]["elapsed_seconds"],
        }
    ]


def test_evaluate_case_uses_production_validation_and_retains_raw_output() -> None:
    class FakeProvider:
        async def generate(self, request: GenerationRequest, *, timeout: float):
            return _unknown_response()

    case = {
        "id": "no-evidence",
        "question": "What can be concluded?",
        "evidence": [],
        "expected_behavior": ["State that evidence is insufficient."],
        "forbidden_behavior": ["Invent a fact."],
    }

    result = asyncio.run(
        evaluation.evaluate_case(FakeProvider(), case, timeout=10, max_retries=0)
    )

    assert result["status"] == "validated"
    assert result["parsed_answer"]["claims"][0]["claim_type"] == "unknown"
    assert result["attempts"][0]["raw_response"] == _unknown_response().text
    assert result["manual_score"]["factual_grounding"] is None


def test_evaluate_case_keeps_raw_invalid_response_for_manual_review() -> None:
    class FakeProvider:
        async def generate(self, request: GenerationRequest, *, timeout: float):
            return GenerationResponse(
                text='{"claims": []}',
                provider="fake",
                model="fake-model",
            )

    case = {"id": "invalid", "question": "Question?", "evidence": []}
    result = asyncio.run(
        evaluation.evaluate_case(FakeProvider(), case, timeout=10, max_retries=0)
    )

    assert result["status"] == "failed"
    assert result["attempts"][0]["raw_response"] == '{"claims": []}'
    assert result["validation_error"]["type"] == "validation_or_runner_error"


def test_run_evaluation_repeats_serially_and_builds_report(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeProvider:
        def __init__(self) -> None:
            self.calls = 0
            self.loop_ids: set[int] = set()

        async def generate(self, request: GenerationRequest, *, timeout: float):
            self.calls += 1
            self.loop_ids.add(id(asyncio.get_running_loop()))
            return _unknown_response()

    provider = FakeProvider()
    monkeypatch.setattr(
        evaluation,
        "get_settings",
        lambda: types.SimpleNamespace(ai_model="fake-model", ai_timeout=10, ai_max_retries=0),
    )
    monkeypatch.setattr(evaluation, "create_ai_provider", lambda settings: provider)
    monkeypatch.setattr(
        evaluation,
        "build_ai_run_metadata",
        lambda settings: {
            "ai_provider": "fake",
            "ai_model": "fake-model",
            "ai_settings": {"context_size": 4096, "temperature": 0.1},
        },
    )
    dataset = {
        "dataset_name": "test",
        "schema_version": 2,
        "cases": [
            {"id": "one", "question": "Question one?", "evidence": []},
            {"id": "two", "question": "Question two?", "evidence": []},
        ],
    }

    report = asyncio.run(
        evaluation.run_evaluation(dataset, repetitions=3, timeout=10, max_retries=0)
    )

    assert provider.calls == 6
    assert len(provider.loop_ids) == 1
    assert report["runtime"]["execution"] == "sequential_single_event_loop"
    assert report["runtime"]["repetitions"] == 3
    assert report["summary"]["total_runs"] == 6
    assert report["summary"]["validated_runs"] == 6
    assert report["summary"]["automatic_semantic_entailment_check"] is False
