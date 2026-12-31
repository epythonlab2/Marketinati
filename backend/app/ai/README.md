# AI runtime contract

The AI package defines provider-neutral contracts only. It does not import a provider SDK,
open a network connection, load a model, or contact an AI service during application startup
or module import.

## Provider implementation

Implement `AIProvider.generate(GenerationRequest, timeout=...)` and return a
`GenerationResponse`. The caller supplies the timeout explicitly. Adapters must translate
provider-specific failures to `AIProviderError` using the stable `AIErrorCategory` values.
Do not include credentials, raw provider responses, request headers, or sensitive prompt
content in exception messages or logs.

Requests bound prompt sizes, output-token limits, and optional temperature. Structured output
is represented by an optional JSON Schema object; adapter implementations are responsible for
translating it to provider capabilities and must not silently claim schema compliance when a
provider cannot enforce it.

## Configuration

AI settings are read from backend environment variables: `AI_PROVIDER`, `AI_MODEL`,
`AI_BASE_URL`, `AI_API_KEY`, `AI_TIMEOUT`, `AI_MAX_RETRIES`, and `AI_TEMPERATURE`.
Credentials are stored as `SecretStr`, excluded from settings representations and serialized
settings output. The default configuration targets a local Ollama endpoint but does not require
Ollama to be installed or running. Model selection remains unset until the target Linux machine
has been benchmarked.

## Research grounding

Research workflows should use `build_research_request` and `generate_research_answer` rather than passing raw source text directly to a provider. The versioned prompt treats retrieved content as untrusted data. The backend validates the strict response schema, verifies that cited evidence IDs were included in the original request, and checks exact source quotations before returning factual claims.

See [the grounding safeguards](../../../docs/ai/grounding-safeguards.md) for the retry policy and the known limitation: exact quotation matching does not prove semantic entailment.

## Local Ollama adapter

Use `create_ai_provider(settings)` from `factory.py`; it lazily returns a cached provider instance and does not contact Ollama during construction. The Ollama adapter accepts only loopback URLs, sends non-streaming requests, forwards structured-output schemas, normalizes token usage, and serializes inference calls on the provider instance. It never downloads models or sends API keys.

`AI_MODEL` stays unset until the target-machine benchmark is reviewed. `AI_CONTEXT_SIZE` defaults to 4096 and is bounded to 256-8192 tokens. Research-run metadata is populated from server settings; clients cannot override provider/model fields, and API keys or base URLs are excluded from the snapshot.
