# Local AI performance and resource acceptance plan

## Reference machine and hard resource limits

All model selection and performance claims must be measured on the actual reference computer:

- Operating system: Linux.
- Processor: Intel Core i5 (record the exact generation and SKU during the run).
- System memory: 16 GB RAM.
- Inference device: CPU only. A candidate run that offloads to a GPU is not comparable.
- Maximum combined Ollama server and model-runner resident memory: 8 GiB.
- Maximum active inference operations: one. Requests must be serialized; no concurrent model generations are permitted in the initial local deployment.

The 8 GiB ceiling is a hard resource limit, not a target to approach casually. Leave the remaining system memory for Linux, PostgreSQL, the FastAPI process, the frontend, and other desktop processes. Stop a run if the Ollama process tree exceeds the ceiling, the operating system starts swapping heavily, or the machine becomes unstable.

Do not set a fixed response-time SLA before collecting measurements. Record observed latency and throughput first, then decide whether the experience is acceptable for the actual research workflows.

## Measurement goals

Measure inference separately from source collection, database work, report generation, and frontend rendering. The benchmark client must send prompts directly to the local Ollama API and record the request and response timings returned by Ollama.

For each candidate, record:

- Exact model name and tag, model digest, quantization, parameter count, and downloaded size.
- License name, source URL, redistribution terms, and any use restrictions.
- Ollama version, Linux distribution/kernel, exact CPU model, logical core count, total RAM, available RAM, and free disk space.
- Context window configured for the run.
- Cold model-load duration.
- Warm request duration and output tokens per second.
- Prompt evaluation duration, generation duration, total duration, input token count, and output token count.
- Peak resident memory for the Ollama server and model-runner process tree, sampled during loading and inference.
- Whether the runtime used CPU only, confirmed with ollama ps.
- Errors, timeouts, malformed structured output, and any system swapping or out-of-memory events.

Keep the raw benchmark output and the human-readable summary. Never report a model's published memory estimate as a measured result.

## Repeatable run protocol

1. Record hardware, operating system, Ollama version, model identity, quantization, and license.
2. Ensure no other model is loaded. Stop unrelated high-memory applications and record available system memory.
3. Configure the candidate's context window and output limit. Keep these values identical across candidates for comparable tests.
4. Stop the candidate model before each cold trial. Send the benchmark request and record model-load and total inference durations.
5. Run at least three cold trials for each prompt profile.
6. Keep the model loaded and run at least five warm trials for each prompt profile. Report median and p95 warm latency, not only the fastest result.
7. Sample Ollama server and runner memory throughout each cold and warm trial. Record the peak.
8. Confirm CPU-only execution using ollama ps. Reject a run if the model is offloaded to a GPU.
9. Run one request at a time. Verify the application-level concurrency limit separately; do not use parallel benchmark requests to improve throughput.
10. Repeat the same run after a restart if results vary materially. Record the variance rather than discarding inconvenient measurements.

Use the same machine power mode and avoid changing CPU governor settings between candidates. Record any environmental differences that cannot be held constant.

## Prompt profiles and context sizes

Use the fixed, version-controlled evaluation cases in the AI quality evaluation set. At minimum, cover:

| Profile | Input size target | Output limit | Purpose |
| --- | ---: | ---: | --- |
| Short extraction | 256-512 tokens | 128 tokens | Structured extraction and basic instruction following |
| Evidence summary | 1,000-1,500 tokens | 256 tokens | Summarize supplied evidence without inventing facts |
| Multi-source comparison | 2,500-3,500 tokens | 384 tokens | Compare evidence and preserve source identifiers |
| Long-context synthesis | 5,000-6,000 tokens | 512 tokens | Detect omissions, contradictions, and uncertainty |

Token counts must be measured using the candidate runtime's tokenizer or reported prompt token counts. Character counts are not a substitute for token counts. If a model cannot accept a profile within the memory ceiling, record the failure rather than silently reducing the prompt.

## Performance and resource acceptance

A candidate is eligible for further consideration only when all of the following are true:

- Peak combined Ollama server and model-runner RSS stays at or below 8 GiB during cold load and inference.
- The system remains stable without sustained heavy swapping or out-of-memory events.
- CPU-only inference is confirmed.
- The runtime can serve one active inference at a time without corrupting results or leaving the model in an unusable state.
- Cold and warm latency, token throughput, and variance are recorded for every required prompt profile.
- The candidate passes the evidence-grounding, structured-output, and uncertainty criteria defined by the quality evaluation set.
- The model license and download source are recorded and compatible with the intended use.

No response-time threshold is asserted in advance. After real measurements are collected, the project owner can decide whether the observed p50/p95 response times are acceptable for an interactive workflow. A candidate that fits memory but is too slow or produces unreliable research output must not become the default.

## Fallback and degradation behavior

If no candidate meets both the quality criteria and the 8 GiB resource ceiling:

- Do not increase the memory ceiling or switch to a paid/hosted model.
- Do not select a model based only on its published size or benchmark claims from another computer.
- Keep AI-assisted research unavailable or explicitly mark it as reduced capability.
- Preserve non-AI evidence collection, filtering, and reporting paths.
- Return a clear local-model-unavailable state to the user; do not fabricate results or silently substitute another model.
- Re-evaluate only after a documented change in the target hardware, model quantization, or runtime.

## Reporting template

Each candidate report must include the hardware/runtime metadata, license, model identity, context configuration, all cold and warm measurements, peak RSS, CPU-only confirmation, quality scores, errors, and a final pass/fail decision with reasons. Include the raw machine-readable measurements so later model comparisons can be reproduced.

## Dependencies

- Model candidates and actual hardware evaluation: issue #115.
- Reproducible local runtime installation: issue #116.
- Evidence-grounded and structured-output evaluation cases: issue #119.
- Provider-neutral runtime contract: issue #117.

This plan defines how to validate resource and performance expectations. The target machine measurements are still required before a model or response-time expectation can be finalized.
