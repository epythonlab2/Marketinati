"""Bounded provider execution and validation for evidence-grounded research."""

import asyncio

from backend.app.ai.contracts import GenerationRequest
from backend.app.ai.grounding import (
    ResearchAnswer,
    ResearchOutputError,
    evidence_content_from_request,
    parse_research_answer,
)
from backend.app.ai.provider import AIErrorCategory, AIProvider, AIProviderError


_RETRYABLE_PROVIDER_ERRORS = {
    AIErrorCategory.UNAVAILABLE,
    AIErrorCategory.TIMEOUT,
    AIErrorCategory.RATE_LIMITED,
    AIErrorCategory.PROVIDER_ERROR,
}
_VALIDATION_FEEDBACK = (
    "VALIDATION FEEDBACK: The previous response failed the required JSON "
    "or evidence-quotation validation. "
    "Return only a corrected JSON object matching the supplied schema. Use only evidence IDs "
    "and exact quotations present in the input. Do not add unsupported factual claims."
)


async def generate_research_answer(
    provider: AIProvider,
    request: GenerationRequest,
    *,
    timeout: float,
    max_retries: int,
) -> ResearchAnswer:
    """Generate a validated answer with a bounded retry budget and enforced timeout."""
    if not 1.0 <= timeout <= 300.0:
        raise ValueError("AI timeout must be between 1 and 300 seconds.")
    if not 0 <= max_retries <= 5:
        raise ValueError("AI retry count must be between 0 and 5.")

    evidence_by_id = evidence_content_from_request(request)
    current_request = request
    for attempt in range(max_retries + 1):
        try:
            response = await asyncio.wait_for(
                provider.generate(current_request, timeout=timeout),
                timeout=timeout,
            )
        except TimeoutError:
            error = AIProviderError(AIErrorCategory.TIMEOUT)
            if attempt >= max_retries:
                raise error from None
            continue
        except AIProviderError as error:
            if error.category not in _RETRYABLE_PROVIDER_ERRORS or attempt >= max_retries:
                raise
            continue
        except Exception:
            error = AIProviderError(AIErrorCategory.PROVIDER_ERROR)
            if attempt >= max_retries:
                raise error from None
            continue

        try:
            return parse_research_answer(response.text, evidence_by_id)
        except ResearchOutputError:
            if attempt >= max_retries:
                raise
            current_request = current_request.model_copy(
                update={
                    "user_prompt": f"{request.user_prompt}\n\n{_VALIDATION_FEEDBACK}",
                }
            )

    raise ResearchOutputError("retry_budget_exhausted")
