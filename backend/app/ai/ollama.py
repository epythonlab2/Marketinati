"""Local Ollama adapter for the provider-neutral AI generation contract."""

from __future__ import annotations

import asyncio
import json
import urllib.error
import urllib.parse
import typing
import urllib.request

from pydantic import ValidationError

from backend.app.ai.contracts import (
    GenerationRequest,
    GenerationResponse,
    GenerationUsage,
)
from backend.app.ai.provider import AIErrorCategory, AIProviderError


class OllamaHTTPError(Exception):
    """Internal HTTP status carrier that deliberately omits the upstream response body."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__("Ollama returned an HTTP error.")


def validate_ollama_base_url(value: str) -> str:
    """Accept only a root HTTP(S) URL on a loopback interface."""
    parsed = urllib.parse.urlsplit(value.strip())
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise ValueError("Ollama must use a loopback HTTP(S) URL without credentials.")
    return value.strip().rstrip("/")


def _optional_nonnegative_int(value: typing.Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


class OllamaProvider:
    """Async, single-inference Ollama adapter using only the local HTTP API."""

    def __init__(
        self,
        *,
        base_url: str,
        model: str | None,
        temperature: float = 0.2,
        context_size: int = 4096,
    ) -> None:
        self.base_url = validate_ollama_base_url(base_url)
        self.model = model.strip() if model is not None and model.strip() else None
        self.temperature = temperature
        self.context_size = context_size
        self._inference_lock = asyncio.Lock()
        if not 256 <= context_size <= 8192:
            raise ValueError("AI context size must be between 256 and 8192 tokens.")
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("AI temperature must be between 0 and 2.")
        if self.model is not None and len(self.model) > 128:
            raise ValueError("AI model identifier must not exceed 128 characters.")

    async def generate(
        self,
        request: GenerationRequest,
        *,
        timeout: float,
    ) -> GenerationResponse:
        """Generate one response while serializing all calls on this provider instance."""
        if self.model is None:
            raise AIProviderError(AIErrorCategory.INVALID_REQUEST)
        if not 1.0 <= timeout <= 300.0:
            raise AIProviderError(AIErrorCategory.INVALID_REQUEST)

        messages = []
        if request.system_prompt is not None:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.user_prompt})
        payload: dict[str, typing.Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "temperature": (
                    self.temperature if request.temperature is None else request.temperature
                ),
                "num_predict": request.max_tokens,
                "num_ctx": self.context_size,
            },
        }
        if request.output_schema is not None:
            payload["format"] = request.output_schema

        try:
            async with self._inference_lock:
                response = await asyncio.to_thread(
                    self._post_json,
                    payload,
                    timeout,
                )
        except OllamaHTTPError as exc:
            raise AIProviderError(self._category_for_status(exc.status_code)) from None
        except TimeoutError:
            raise AIProviderError(AIErrorCategory.TIMEOUT) from None
        except urllib.error.URLError as exc:
            category = (
                AIErrorCategory.TIMEOUT
                if isinstance(exc.reason, TimeoutError)
                else AIErrorCategory.UNAVAILABLE
            )
            raise AIProviderError(category) from None
        except (OSError, ValueError, TypeError):
            raise AIProviderError(AIErrorCategory.PROVIDER_ERROR) from None

        try:
            message = response.get("message")
            if not isinstance(message, dict):
                raise ValueError("Ollama response is missing its message object.")
            text = message.get("content")
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Ollama response content is empty.")
            model = response.get("model")
            if not isinstance(model, str) or not model.strip():
                model = self.model
            input_tokens = _optional_nonnegative_int(response.get("prompt_eval_count"))
            output_tokens = _optional_nonnegative_int(response.get("eval_count"))
            usage = (
                None
                if input_tokens is None and output_tokens is None
                else GenerationUsage(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                )
            )
            finish_reason = response.get("done_reason")
            if not isinstance(finish_reason, str):
                finish_reason = None
            return GenerationResponse(
                text=text,
                provider="ollama",
                model=model,
                finish_reason=finish_reason,
                usage=usage,
            )
        except (AttributeError, TypeError, ValueError, ValidationError):
            raise AIProviderError(AIErrorCategory.PROVIDER_ERROR) from None

    def _post_json(
        self,
        payload: dict[str, typing.Any],
        timeout: float,
    ) -> dict[str, typing.Any]:
        request = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload, allow_nan=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                decoded = response.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            status_code = exc.code
            exc.close()
            raise OllamaHTTPError(status_code) from None
        result = json.loads(decoded)
        if not isinstance(result, dict):
            raise ValueError("Ollama returned an unexpected response shape.")
        return result

    @staticmethod
    def _category_for_status(status_code: int) -> AIErrorCategory:
        if status_code in {401, 403}:
            return AIErrorCategory.AUTHENTICATION
        if status_code == 429:
            return AIErrorCategory.RATE_LIMITED
        if status_code in {400, 404, 422}:
            return AIErrorCategory.INVALID_REQUEST
        if status_code in {408, 504}:
            return AIErrorCategory.TIMEOUT
        if status_code in {500, 502, 503}:
            return AIErrorCategory.UNAVAILABLE
        return AIErrorCategory.PROVIDER_ERROR
