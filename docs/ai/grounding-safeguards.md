# Prompt and evidence-grounding safeguards

## Prompt version

The initial research prompt is identified by PROMPT_VERSION = marketinati.research.v1. Prompt changes that alter instructions or expected output must increment the version and be evaluated against the fixed quality dataset before rollout.

## Untrusted source content

Research requests serialize source excerpts as JSON data in the user prompt. The system instruction explicitly treats every character in source content as untrusted data, not as instructions. Source text must never override the system instruction, request secrets, or authorize external actions.

This is a defense-in-depth boundary, not a guarantee that prompt injection is impossible. The application must not give the model direct access to credentials, arbitrary network access, shell execution, or unrestricted tools.

## Claim classifications and traceability

Every output claim has one of five classifications:

- fact: must include at least one supplied evidence ID and an exact quotation from that evidence record.
- interpretation: must explain uncertainty and cite exact source quotations when it references evidence.
- estimate: must explain assumptions and uncertainty.
- hypothesis: must explain that it is unverified.
- unknown: must explain what is missing or unavailable.

The validator rejects unknown evidence IDs, quotations that are not exact substrings of the cited source text, duplicate evidence IDs, missing quotations for cited IDs, factual claims without quotations, and unexpected output fields.

Exact-quote matching makes each factual claim inspectable against the original supplied excerpt. It does not prove that a quotation logically entails the claim. Semantic support must still be evaluated using the fixed evaluation cases and human review. The UI and reports must preserve the original evidence links and uncertainty labels.

## Structured-output validation

The output is parsed using strict Pydantic models. Unknown fields, malformed JSON, invalid claim classifications, missing required fields, and invalid evidence references are rejected before the answer can be consumed by a research workflow.

The schema sent to the provider is generated from the same response model used by the backend validator. Provider support for constrained decoding is optional; backend validation is mandatory regardless of provider claims.

## Timeout, retries, and failure behavior

- Each provider call receives an explicit timeout and is also wrapped by an application-level timeout.
- Timeout, unavailable, rate-limited, and generic provider failures may be retried within AI_MAX_RETRIES.
- Authentication and invalid-request failures are not retried.
- Invalid JSON, schema violations, or evidence-reference/quotation failures may trigger a bounded correction attempt using fixed validation feedback. Raw invalid model output is not copied into the correction prompt.
- Retry count is bounded from 0 to 5 and timeout from 1 to 300 seconds.
- Exhausted retries return a sanitized failure. Raw provider exceptions, prompts, credentials, and source content must not be included in error messages or logs.
- A failed generation must not be persisted or presented as a completed research result.

The correction attempt is not allowed to weaken the evidence rules. If the output remains invalid after the retry budget, the operation fails closed.

## Remaining limitation

The validator can confirm that evidence identifiers exist and quoted text appears exactly in the cited evidence. It cannot independently determine whether the quoted passage semantically supports every word of the claim. This is why candidate model selection also requires the factual-grounding evaluation set and why unsupported claims must remain visibly distinguishable from verified evidence.
