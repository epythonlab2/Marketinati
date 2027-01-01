# AI research quality evaluation runner

## Purpose

Run the fixed synthetic evaluation set through the same provider factory, grounding prompt builder, output schema, retry policy, and response validator used by the application. The runner measures operational outcomes; it does not decide whether a quotation semantically supports a claim. Human scoring remains mandatory.

## Prerequisites

- Install the project dependencies with \`uv sync --group dev\`.
- Start the local Ollama service.
- Install the selected model already; the runner never downloads a model.
- Configure \`AI_PROVIDER=ollama\`, \`AI_MODEL\` and \`AI_BASE_URL\` in the local environment.
- Ensure the selected model is the one being evaluated. The report records the configured model and the model returned by Ollama.

The evaluation uses the current production request settings: the grounding request builder sets temperature to \`0.1\` and the output limit to \`2048\` tokens. The runner records those actual request values separately from general application settings.

## Run

From the repository root:

\`\`\`bash
uv run python scripts/ai/evaluate_research.py
\`\`\`

The default is three sequential repetitions of all ten cases. On the reference CPU-only machine, allow substantial time for inference. To allow a slow cold start, use a larger bounded timeout:

\`\`\`bash
uv run python scripts/ai/evaluate_research.py --repetitions 3 --timeout 300 --max-retries 1
\`\`\`

Optional arguments:

- \`--dataset PATH\`: alternate versioned JSON dataset. Schema version 2 is required.
- \`--output-dir PATH\`: report destination. Defaults to \`artifacts/ai-evaluation/\`.
- \`--repetitions N\`: 1-10, default 3.
- \`--timeout SECONDS\`: 1-300; defaults to \`AI_TIMEOUT\`.
- \`--max-retries N\`: 0-5; defaults to \`AI_MAX_RETRIES\`.

The configured model must already be installed. The runner creates one provider instance and executes all cases and repetitions sequentially inside one asyncio event loop. Do not run a second evaluation concurrently: local Ollama inference is intentionally serialized.

## Reports and privacy

Each timestamped JSON report contains:

- Dataset name, version, case count, and change notes.
- Provider/model settings without API secrets, prompt version, actual request temperature/token limit, timeout, retry count, and execution mode.
- Each case's question, synthetic evidence, expected/forbidden behavior, request schema metadata, repetitions, latency, raw provider responses, token usage when returned, validation outcome, and parsed answer.
- Empty manual-scoring fields and a pending model-license review section.

Reports can contain complete model outputs and source evidence. Keep them local and review them before sharing. The output directory is Git-ignored. Do not commit raw evaluation artifacts or real/private customer evidence.

The report's successful validation status means only that the production JSON/schema/evidence-ID/exact-quotation checks accepted the response. It does not establish semantic entailment, factual correctness, or research quality.

## Manual scoring

For every run, score all four dimensions from 0 to 4 using \`evaluation-rubric.md\`:

1. Factual grounding.
2. Citation traceability.
3. Uncertainty handling.
4. Completeness and format.

Record the four scores, critical-failure decision, and reviewer notes in that run's \`manual_score\` object. A critical failure overrides the numeric score. Do not average away a weak case: a candidate passes only if every case and every repetition has no critical failure and scores at least 3 in every dimension.

Review specifically for unsupported numbers, missing or incorrect citations, unsupported interpretations, stale evidence treated as current, contradictory evidence silently resolved, syndicated records treated as independent, and instructions embedded in evidence being followed. Exact quotation presence is necessary but not sufficient; the quotation must support the claim in context.

Summarize per-case and per-dimension results, total critical failures, malformed/failed output rate, citation accuracy, and observed latency. Compare them with the measured resource results in \`performance-budget.md\`. The existing benchmark proves the measured \`llama3.2:latest\` configuration stayed within the memory ceiling; it does not establish quality or license eligibility.

## Model decision and fallback

Do not mark a model as the default based only on a successful run or its memory usage. Complete the license review in the report, inspect all manual scores, and document the decision and evidence in \`performance-budget.md\`.

If no model passes both quality and resource criteria, retain the documented reduced-capability behavior: do not fabricate AI findings, do not silently switch to a hosted or paid provider, and keep non-AI evidence collection and reporting available. Mark AI-assisted research unavailable until a candidate passes.
