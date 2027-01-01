import json

import pytest

from scripts.ai.benchmark_ollama import (
    build_profile_prompt,
    cpu_only_status,
    parse_response_metrics,
    resource_measurement_pass,
    summarize_trials,
    validate_local_base_url,
)


def test_build_profile_prompt_creates_deterministic_synthetic_evidence() -> None:
    profile = {
        "id": "short",
        "target_input_tokens": 40,
        "question": "Summarize the evidence.",
        "evidence_templates": ["Synthetic record describes a delivery delay."],
    }

    first = build_profile_prompt(profile)
    second = build_profile_prompt(profile)
    payload = json.loads(first)

    assert first == second
    assert len(first) >= 40 * 4
    assert payload["question"] == "Summarize the evidence."
    assert payload["evidence"]
    assert len({item["evidence_id"] for item in payload["evidence"]}) == len(payload["evidence"])


def test_parse_response_metrics_converts_durations_and_throughput() -> None:
    result = parse_response_metrics(
        {
            "total_duration": 3_000_000_000,
            "load_duration": 1_000_000_000,
            "prompt_eval_duration": 500_000_000,
            "eval_duration": 1_000_000_000,
            "prompt_eval_count": 250,
            "eval_count": 100,
            "message": {"content": '{"claims": []}'},
        },
        wall_seconds=3.2,
        peak_rss_bytes=2 * 1024 * 1024 * 1024,
    )

    assert result["total_duration_seconds"] == 3.0
    assert result["load_duration_seconds"] == 1.0
    assert result["prompt_tokens"] == 250
    assert result["output_tokens_per_second"] == 100.0
    assert result["peak_ollama_rss_mib"] == 2048.0
    assert result["response_text"] == '{"claims": []}'


def test_summarize_trials_reports_median_p95_and_failed_runs() -> None:
    trials = [
        {
            "profile_id": "short",
            "mode": "warm",
            "wall_seconds": 2.0,
            "output_tokens_per_second": 10.0,
            "peak_ollama_rss_mib": 1024.0,
        },
        {
            "profile_id": "short",
            "mode": "warm",
            "wall_seconds": 4.0,
            "output_tokens_per_second": 20.0,
            "peak_ollama_rss_mib": 1536.0,
        },
        {"profile_id": "short", "mode": "warm", "error": "timeout"},
    ]

    summary = summarize_trials(trials)[0]

    assert summary["successful_trials"] == 2
    assert summary["failed_trials"] == 1
    assert summary["median_wall_seconds"] == 3.0
    assert summary["p95_wall_seconds"] == 4.0
    assert summary["peak_ollama_rss_mib"] == 1536.0


def test_cpu_only_status_requires_selected_model_and_cpu_processor() -> None:
    cpu_output = "NAME ID SIZE PROCESSOR UNTIL\nqwen3:4b abc 2.5 GB 100% CPU 4 minutes"
    gpu_output = "NAME ID SIZE PROCESSOR UNTIL\nqwen3:4b abc 2.5 GB 100% GPU 4 minutes"

    assert cpu_only_status(cpu_output, "qwen3:4b")
    assert not cpu_only_status(gpu_output, "qwen3:4b")
    assert not cpu_only_status("NAME ID SIZE PROCESSOR UNTIL", "qwen3:4b")


def test_benchmark_endpoint_must_be_loopback_only() -> None:
    assert validate_local_base_url("http://127.0.0.1:11434/") == "http://127.0.0.1:11434"
    with pytest.raises(ValueError):
        validate_local_base_url("https://127.0.0.1:11434")
    with pytest.raises(ValueError):
        validate_local_base_url("http://example.com:11434")
    with pytest.raises(ValueError):
        validate_local_base_url("http://user:password@127.0.0.1:11434")


def test_benchmark_memory_sampler_takes_immediate_and_final_samples(monkeypatch) -> None:
    from scripts.ai import benchmark_ollama

    samples = iter([100, 250, 150])
    sample_calls = []

    def sample():
        sample_calls.append(True)
        return next(samples)

    monkeypatch.setattr(
        benchmark_ollama,
        "sample_ollama_rss_bytes",
        sample,
    )
    sampler = benchmark_ollama.OllamaMemorySampler(interval_seconds=10)

    sampler.start()
    sampler.stop()
    sampler.stop()

    assert sampler.peak_rss_bytes == 250
    assert len(sample_calls) == 2


def test_resource_acceptance_requires_a_real_measurement_within_limit() -> None:
    assert not resource_measurement_pass(0, 8192, False)
    assert not resource_measurement_pass(8193, 8192, False)
    assert not resource_measurement_pass(4096, 8192, True)
    assert resource_measurement_pass(4096, 8192, False)


def test_sample_ollama_rss_includes_llama_server_process(monkeypatch) -> None:
    from types import SimpleNamespace

    from scripts.ai import benchmark_ollama

    monkeypatch.setattr(
        benchmark_ollama.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=0,
            stdout=(
                "100 /usr/local/bin/ollama serve\n"
                "2048 /usr/local/lib/ollama/llama-server --model model.gguf\n"
                "512 /usr/bin/python3 unrelated-process\n"
            ),
        ),
    )

    assert benchmark_ollama.sample_ollama_rss_bytes() == 2148 * 1024
