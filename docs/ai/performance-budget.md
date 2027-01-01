# Local AI performance and resource acceptance plan

## Reference machine and hard resource limits

All model selection and performance claims must be measured on the actual reference computer:

- Operating system: Linux (Kali GNU/Linux Rolling; kernel 7.1.5+kali-amd64 for the recorded run).
- Processor: Intel Core i5-6200U @ 2.30 GHz, 2 cores / 4 logical CPUs.
- System memory: 15,875 MiB (approximately 15.5 GiB).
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

## Recorded reference-machine benchmark: llama3.2:latest

A full benchmark was completed on 2027-01-01 using the protocol above.

### Model and runtime

- Exact tag: `llama3.2:latest`.
- Model identity: 3.2B parameters, GGUF, Q4_K_M quantization.
- Model digest: `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`.
- Download size: 2,019,393,189 bytes.
- Ollama version: 0.32.3.
- Context size: 8,192 tokens.
- Trials: 3 cold and 5 warm per profile, 32 total.
- Request timeout: 600 seconds.
- Concurrency: one sequential inference.
- CPU-only check: passed for all four profiles.
- Resource check: passed.
- Overall benchmark status: `measured`.

### Results

| Profile | Prompt tokens | Cold median | Cold p95 | Warm median | Warm p95 | Warm tokens/s | Peak RSS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Short extraction | 387 | 35.16 s | 35.50 s | 10.36 s | 10.77 s | 6.520 | 3,036.11 MiB |
| Evidence summary | 1,042 | 85.77 s | 122.57 s | 19.95 s | 20.61 s | 5.006 | 3,109.93 MiB |
| Multi-source comparison | 2,473 | 229.67 s | 236.49 s | 56.46 s | 85.71 s | 2.996 | 3,117.48 MiB |
| Long-context synthesis | 4,473 | 375.11 s | 430.14 s | 51.43 s | 51.59 s | 2.078 | 3,121.03 MiB |

The maximum observed combined Ollama RSS was 3,121.03 MiB (approximately 3.05 GiB), below the 8 GiB ceiling. All 32 requests completed, with zero failed trials and no RSS sampling errors. CPU-only execution was confirmed using `ollama ps`.

The long-context profile used 4,473 measured prompt tokens, which is below the nominal 5,000-6,000-token target. Treat these results as the measured workload, not as proof that a 6,000-token prompt has been benchmarked. The benchmark's 100 ms RSS sampling interval may miss shorter memory spikes.

### Interpretation and limitations

This run demonstrates that this exact model tag and configuration fit the resource ceiling on the recorded i5-6200U machine. It also establishes the observed cold and warm latency for these synthetic performance prompts. Long-context cold inference is slow (375.11-second median), and multi-source warm p95 is notably higher than its median.

The benchmark prompts are synthetic performance fixtures. Their responses are not a research-quality evaluation. This result does not establish evidence-grounding accuracy, reliable source attribution, structured-output compliance across the evaluation set, or suitability as Marketinati's default model. The exact tag's license must also be recorded and reviewed before adoption.

Raw report (kept locally; benchmark artifacts are Git-ignored):
`artifacts/ai-benchmark/llama3.2-latest-20270101T034934Z.json`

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

This plan defines how to validate resource and performance expectations. The recorded run satisfies the resource-measurement portion for the exact model tag and hardware configuration above; model quality, license review, and final model selection remain separate requirements.


## Preliminary license review: llama3.2:latest

Reviewed on 2027-01-01 against the model card and the linked Meta terms:

- Exact Ollama model page: https://ollama.com/library/llama3.2:latest
- Meta Llama 3.2 Community License Agreement: https://dev.meta.ai/llama/llama3_2/license
- Meta Llama 3.2 Acceptable Use Policy: https://www.llama.com/llama3_2/use-policy

The Ollama model page identifies this tag as Meta Llama 3.2, approximately 3.21B parameters, Q4_K_M, and displays the Llama 3.2 Community License Agreement. Its model digest prefix matches the digest recorded in the benchmark report.

The agreement grants a non-exclusive, worldwide, non-transferable, royalty-free limited license to use, reproduce, distribute, copy, create derivative works of, and modify the Llama Materials, subject to its conditions. This is a custom community license, not an OSI-approved open-source license. The agreement incorporates Meta's Acceptable Use Policy. It also contains an additional commercial licensing condition for licensees whose products or services exceeded 700 million monthly active users in the month before the model release date.

If Llama Materials, derivatives, or a product/service containing them are distributed, the agreement requires providing a copy of the agreement, prominently displaying "Built with Llama" in a related website/UI/documentation, and retaining the specified Meta attribution notice in distributed copies. The acceptable-use restrictions and applicable-law obligations also apply.

### Project impact and decision

Marketinati currently uses a locally installed Ollama model and does not bundle model weights in the application repository. Keep model installation separate from application distribution. Before distributing weights, a derivative, or an integrated product that contains Llama Materials, include the required license and attribution materials and complete a deployment-specific review of the "Built with Llama" requirement. Review the current agreement and policy again before any commercial release because terms may change.

**Preliminary outcome:** the published terms do not impose a general prohibition on ordinary commercial use, but use is conditional on the agreement and acceptable-use policy. The model is eligible for continued local evaluation, not yet approved as the permanent product default. This is a project-level compliance note, not legal advice.

The quality gate remains open until the target-machine evaluation is completed and manually scored. License eligibility does not establish model quality.
