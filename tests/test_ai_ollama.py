import asyncio
import threading
import time
import urllib.error

import pytest

from backend.app.ai.contracts import GenerationRequest
from backend.app.ai.factory import create_ai_provider
from backend.app.ai.ollama import (
    OllamaHTTPError,
    OllamaProvider,
    validate_ollama_base_url,
)
from backend.app.ai.provider import AIErrorCategory, AIProviderError
from backend.app.core.config import Settings


def _request() -> GenerationRequest:
    return GenerationRequest(
        system_prompt="Use only the supplied evidence.",
        user_prompt='{"question":"Summarize the evidence."}',
        output_schema={"type": "object", "properties": {"claims": {"type": "array"}}},
        temperature=0.4,
        max_tokens=128,
    )


class FakeOllamaProvider(OllamaProvider):
    def __init__(self, *, model: str | None = "qwen3:4b") -> None:
        super().__init__(
            base_url="http://127.0.0.1:11434",
            model=model,
            temperature=0.2,
        )
        self.payloads: list[dict] = []
        self.response: dict = {
            "model": "qwen3:4b",
            "message": {"content": '{"claims": []}'},
            "done_reason": "stop",
            "prompt_eval_count": 42,
            "eval_count": 18,
        }

    def _post_json(self, payload: dict, timeout: float) -> dict:
        self.payloads.append(payload)
        return self.response


def test_ollama_provider_translates_and_normalizes_generation() -> None:
    provider = FakeOllamaProvider()
    response = asyncio.run(provider.generate(_request(), timeout=10))

    payload = provider.payloads[0]
    assert payload["model"] == "qwen3:4b"
    assert payload["stream"] is False
    assert payload["format"] == _request().output_schema
    assert payload["options"] == {
        "temperature": 0.4,
        "num_predict": 128,
        "num_ctx": 4096,
    }
    assert payload["messages"][0]["role"] == "system"
    assert response.provider == "ollama"
    assert response.model == "qwen3:4b"
    assert response.text == '{"claims": []}'
    assert response.finish_reason == "stop"
    assert response.usage is not None
    assert response.usage.input_tokens == 42
    assert response.usage.output_tokens == 18


def test_ollama_provider_uses_configured_temperature_when_request_omits_it() -> None:
    provider = FakeOllamaProvider()
    request = GenerationRequest(user_prompt="Question.", temperature=None)

    asyncio.run(provider.generate(request, timeout=10))

    assert provider.payloads[0]["options"]["temperature"] == 0.2
    assert "format" not in provider.payloads[0]


def test_unset_model_fails_only_when_generation_is_requested() -> None:
    provider = FakeOllamaProvider(model=None)

    with pytest.raises(AIProviderError) as error:
        asyncio.run(provider.generate(_request(), timeout=10))

    assert error.value.category is AIErrorCategory.INVALID_REQUEST
    assert provider.payloads == []


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com:11434",
        "http://example.com:11434",
        "http://user:password@127.0.0.1:11434",
        "http://127.0.0.1:11434/api",
        "http://127.0.0.1:11434/?token=value",
    ],
)
def test_ollama_rejects_non_loopback_or_credentialed_urls(value: str) -> None:
    with pytest.raises(ValueError):
        validate_ollama_base_url(value)


def test_ollama_accepts_loopback_hosts() -> None:
    assert validate_ollama_base_url("http://127.0.0.1:11434/") == (
        "http://127.0.0.1:11434"
    )
    assert validate_ollama_base_url("http://localhost:11434") == (
        "http://localhost:11434"
    )
    assert validate_ollama_base_url("http://[::1]:11434") == (
        "http://[::1]:11434"
    )


@pytest.mark.parametrize(
    ("status_code", "category"),
    [
        (401, AIErrorCategory.AUTHENTICATION),
        (403, AIErrorCategory.AUTHENTICATION),
        (429, AIErrorCategory.RATE_LIMITED),
        (400, AIErrorCategory.INVALID_REQUEST),
        (404, AIErrorCategory.INVALID_REQUEST),
        (503, AIErrorCategory.UNAVAILABLE),
        (504, AIErrorCategory.TIMEOUT),
        (418, AIErrorCategory.PROVIDER_ERROR),
    ],
)
def test_ollama_maps_http_statuses_to_safe_categories(
    status_code: int,
    category: AIErrorCategory,
) -> None:
    class FailingProvider(FakeOllamaProvider):
        def _post_json(self, payload: dict, timeout: float) -> dict:
            raise OllamaHTTPError(status_code)

    with pytest.raises(AIProviderError) as error:
        asyncio.run(FailingProvider().generate(_request(), timeout=10))

    assert error.value.category is category
    assert str(status_code) not in str(error.value)


def test_ollama_maps_connection_and_timeout_failures() -> None:
    class ConnectionFailure(FakeOllamaProvider):
        def _post_json(self, payload: dict, timeout: float) -> dict:
            raise urllib.error.URLError(ConnectionRefusedError("private detail"))

    class TimeoutFailure(FakeOllamaProvider):
        def _post_json(self, payload: dict, timeout: float) -> dict:
            raise TimeoutError("private timeout detail")

    with pytest.raises(AIProviderError) as unavailable:
        asyncio.run(ConnectionFailure().generate(_request(), timeout=10))
    with pytest.raises(AIProviderError) as timeout:
        asyncio.run(TimeoutFailure().generate(_request(), timeout=10))

    assert unavailable.value.category is AIErrorCategory.UNAVAILABLE
    assert timeout.value.category is AIErrorCategory.TIMEOUT
    assert "private" not in str(unavailable.value)
    assert "private" not in str(timeout.value)


def test_ollama_rejects_malformed_response_without_exposing_body() -> None:
    class MalformedProvider(FakeOllamaProvider):
        def _post_json(self, payload: dict, timeout: float) -> dict:
            return {"message": {"content": ""}, "private": "secret response"}

    with pytest.raises(AIProviderError) as error:
        asyncio.run(MalformedProvider().generate(_request(), timeout=10))

    assert error.value.category is AIErrorCategory.PROVIDER_ERROR
    assert "secret" not in str(error.value)


def test_ollama_serializes_concurrent_calls_on_one_provider() -> None:
    class ConcurrentProvider(FakeOllamaProvider):
        def __init__(self) -> None:
            super().__init__()
            self.active = 0
            self.max_active = 0
            self.counter_lock = threading.Lock()

        def _post_json(self, payload: dict, timeout: float) -> dict:
            with self.counter_lock:
                self.active += 1
                self.max_active = max(self.max_active, self.active)
            time.sleep(0.05)
            with self.counter_lock:
                self.active -= 1
            return self.response

    provider = ConcurrentProvider()

    async def run_two() -> None:
        await asyncio.gather(
            provider.generate(_request(), timeout=10),
            provider.generate(_request(), timeout=10),
        )

    asyncio.run(run_two())

    assert provider.max_active == 1


def test_provider_factory_is_lazy_and_reuses_local_provider() -> None:
    settings = Settings(
        _env_file=None,
        AI_PROVIDER="ollama",
        AI_MODEL=None,
        AI_BASE_URL="http://127.0.0.1:11434",
        AI_CONTEXT_SIZE=2048,
    )

    first = create_ai_provider(settings)
    second = create_ai_provider(settings)

    assert isinstance(first, OllamaProvider)
    assert first.context_size == 2048
    assert first is second


def test_provider_factory_rejects_unsupported_provider() -> None:
    settings = Settings(_env_file=None, AI_PROVIDER="hosted-provider")

    with pytest.raises(AIProviderError) as error:
        create_ai_provider(settings)

    assert error.value.category is AIErrorCategory.INVALID_REQUEST


def test_provider_factory_rejects_non_loopback_ollama_endpoint() -> None:
    settings = Settings(
        _env_file=None,
        AI_PROVIDER="ollama",
        AI_BASE_URL="http://example.com:11434",
    )

    with pytest.raises(AIProviderError) as error:
        create_ai_provider(settings)

    assert error.value.category is AIErrorCategory.INVALID_REQUEST


def test_ollama_rejects_invalid_timeout_without_network_access() -> None:
    provider = FakeOllamaProvider()

    with pytest.raises(AIProviderError) as error:
        asyncio.run(provider.generate(_request(), timeout=0))

    assert error.value.category is AIErrorCategory.INVALID_REQUEST
    assert provider.payloads == []
