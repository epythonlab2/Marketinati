"""Bounded provider execution and validation for evidence-grounded research."""

import asyncio

import backend.app.ai.contracts as contracts
import backend.app.ai.grounding as grounding
import backend.app.ai.provider as ai_provider


_RETRYABLE_PROVIDER_ERRORS = {
    ai_provider.AIErrorCategory.UNAVAILABLE,
    ai_provider.AIErrorCategory.TIMEOUT,
    ai_provider.AIErrorCategory.RATE_LIMITED,
    ai_provider.AIErrorCategory.PROVIDER_ERROR,
}
_VALIDATION_FEEDBACK = (
    "VALIDATION FEEDBACK: The previous response failed the required JSON "
    "or evidence-quotation validation. "
    "Return only a corrected JSON object matching the supplied schema. Use only evidence IDs "
    "and exact quotations present in the input. Do not add unsupported factual claims."
)


async def generate_research_answer(
    provider: ai_provider.AIProvider,
    request: contracts.GenerationRequest,
    *,
    timeout: float,
    max_retries: int,
) -> grounding.ResearchAnswer:
    """Generate a validated answer with a bounded retry budget and enforced timeout."""
    if not 1.0 <= timeout <= 300.0:
        raise ValueError("AI timeout must be between 1 and 300 seconds.")
    if not 0 <= max_retries <= 5:
        raise ValueError("AI retry count must be between 0 and 5.")

    evidence_by_id = grounding.evidence_content_from_request(request)
    current_request = request
    for attempt in range(max_retries + 1):
        try:
            response = await asyncio.wait_for(
                provider.generate(current_request, timeout=timeout),
                timeout=timeout,
            )
        except TimeoutError:
            error = ai_provider.AIProviderError(ai_provider.AIErrorCategory.TIMEOUT)
            if attempt >= max_retries:
                raise error from None
            continue
        except ai_provider.AIProviderError as error:
            if error.category not in _RETRYABLE_PROVIDER_ERRORS or attempt >= max_retries:
                raise
            continue
        except Exception:
            error = ai_provider.AIProviderError(ai_provider.AIErrorCategory.PROVIDER_ERROR)
            if attempt >= max_retries:
                raise error from None
            continue

        try:
            return grounding.parse_research_answer(response.text, evidence_by_id)
        except grounding.ResearchOutputError:
            if attempt >= max_retries:
                raise
            corrected_prompt = f"{request.user_prompt}\n\n{_VALIDATION_FEEDBACK}"
            if len(corrected_prompt) > 100_000:
                raise grounding.ResearchOutputError("retry_prompt_too_large")
            current_request = current_request.model_copy(
                update={"user_prompt": corrected_prompt}
            )

    raise grounding.ResearchOutputError("retry_budget_exhausted")
