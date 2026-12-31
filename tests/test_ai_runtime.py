import pytest
from pydantic import ValidationError

from backend.app.ai.contracts import GenerationRequest, GenerationResponse, GenerationUsage
from backend.app.ai.provider import AIErrorCategory, AIProvider, AIProviderError
from backend.app.core.config import Settings


def test_ai_settings_have_local_defaults_without_model_selection() -> None:
    settings = Settings(_env_file=None)

    assert settings.ai_provider == "ollama"
    assert settings.ai_model is None
    assert settings.ai_base_url == "http://127.0.0.1:11434"
    assert settings.ai_timeout == 60.0
    assert settings.ai_max_retries == 2
    assert settings.ai_temperature == 0.2
    assert settings.ai_context_size == 4096


def test_ai_settings_read_provider_neutral_environment(monkeypatch) -> None:
    monkeypatch.setenv("AI_PROVIDER", "Example_Provider")
    monkeypatch.setenv("AI_MODEL", " example-model ")
    monkeypatch.setenv("AI_BASE_URL", "https://ai.example.test/v1/")
    monkeypatch.setenv("AI_TIMEOUT", "30")
    monkeypatch.setenv("AI_MAX_RETRIES", "4")
    monkeypatch.setenv("AI_TEMPERATURE", "0.7")
    monkeypatch.setenv("AI_CONTEXT_SIZE", "2048")

    settings = Settings(_env_file=None)

    assert settings.ai_provider == "example_provider"
    assert settings.ai_model == "example-model"
    assert settings.ai_base_url == "https://ai.example.test/v1"
    assert settings.ai_timeout == 30.0
    assert settings.ai_max_retries == 4
    assert settings.ai_temperature == 0.7
    assert settings.ai_context_size == 2048


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("AI_TIMEOUT", "0"),
        ("AI_TIMEOUT", "301"),
        ("AI_MAX_RETRIES", "-1"),
        ("AI_MAX_RETRIES", "6"),
        ("AI_TEMPERATURE", "-0.1"),
        ("AI_TEMPERATURE", "2.1"),
        ("AI_CONTEXT_SIZE", "255"),
        ("AI_CONTEXT_SIZE", "8193"),
        ("AI_PROVIDER", "p" * 41),
        ("AI_BASE_URL", "file:///tmp/model"),
        ("AI_BASE_URL", "https://user:password@example.test"),
        ("AI_BASE_URL", "https://example.test?token=secret"),
        ("AI_PROVIDER", " "),
    ],
)
def test_invalid_ai_settings_are_rejected(monkeypatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_ai_api_key_is_hidden_from_repr_and_serialized_settings(monkeypatch) -> None:
    monkeypatch.setenv("AI_API_KEY", "do-not-leak-this-secret")

    settings = Settings(_env_file=None)

    assert "do-not-leak-this-secret" not in repr(settings)
    assert "ai_api_key" not in settings.model_dump()
    assert "do-not-leak-this-secret" not in settings.model_dump_json()


def test_generation_request_validates_prompt_and_generation_bounds() -> None:
    request = GenerationRequest(user_prompt="Assess this market.", max_tokens=512)

    assert request.user_prompt == "Assess this market."
    assert request.max_tokens == 512

    with pytest.raises(ValidationError):
        GenerationRequest(user_prompt="   ")
    with pytest.raises(ValidationError):
        GenerationRequest(user_prompt="prompt", max_tokens=9_000)
    with pytest.raises(ValidationError):
        GenerationRequest(user_prompt="prompt", temperature=2.1)
    with pytest.raises(ValidationError):
        GenerationRequest(user_prompt="prompt", output_schema={"bad": object()})
    large_schema = {"description": "x" * 33_000}
    with pytest.raises(ValidationError):
        GenerationRequest(user_prompt="prompt", output_schema=large_schema)


def test_generation_response_uses_normalized_provider_metadata() -> None:
    response = GenerationResponse(
        text="Evidence-based summary.",
        provider="ollama",
        model="benchmark-selected-later",
        usage=GenerationUsage(input_tokens=12, output_tokens=8),
    )

    assert response.provider == "ollama"
    assert response.usage is not None
    assert response.usage.output_tokens == 8


def test_provider_protocol_is_async_and_errors_are_sanitized() -> None:
    class FakeProvider:
        async def generate(self, request: GenerationRequest, *, timeout: float):
            return GenerationResponse(text=request.user_prompt, provider="fake", model="test")

    assert isinstance(FakeProvider(), AIProvider)

    error = AIProviderError(AIErrorCategory.TIMEOUT)
    assert error.category is AIErrorCategory.TIMEOUT
    assert "TIMEOUT" not in str(error)
    assert "secret" not in str(error)
