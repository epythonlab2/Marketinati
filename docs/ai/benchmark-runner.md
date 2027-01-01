# Running the local Ollama benchmark

The benchmark is intended for the Linux reference computer: Intel Core i5, 16 GB RAM, CPU-only inference, and an 8 GiB combined Ollama/model-runner RSS ceiling. The recorded reference run used an Intel Core i5-6200U @ 2.30 GHz with 4 logical CPUs.

## Before running

1. Install Ollama using local-runtime.md.
2. Disable cloud features with OLLAMA_NO_CLOUD=1 and keep the API on loopback.
3. Confirm that the model candidate is approved for testing and that its exact tag and license are recorded in model-candidates.md.
4. Download that exact tag manually. The benchmark script never downloads or changes models.
5. Ensure no other model is loaded and no other benchmark is running.

For example, after explicit approval of a candidate, the download is a separate manual action:

~~~bash
ollama pull approved-model:tag
ollama list
~~~

Do not copy the example tag literally.

## Run the benchmark

From the repository root:

~~~bash
uv sync --all-groups
uv run python scripts/ai/benchmark_ollama.py \
  --model approved-model:tag \
  --context-size 8192 \
  --cold-runs 3 \
  --warm-runs 5 \
  --timeout 600 \
  --max-rss-mib 8192
~~~

Replace approved-model:tag with the exact tag that was manually installed. Run one candidate at a time. The script sends sequential requests, unloads the model before each cold trial, and keeps it loaded for warm trials.

Use a 600-second per-request timeout for the reference machine and these four default workload profiles. The measured long-context cold requests took approximately 375-430 seconds, so the previous 300-second example timeout was insufficient for this workload. The timeout is a safety bound, not a response-time target or an acceptance SLA. If a different machine or workload is used, record the changed timeout with the results.

The default benchmark profiles target approximately 384, 1,200, 3,000, and 5,500 input tokens. Actual prompt token counts reported by Ollama are recorded in the JSON output. Use an 8,192-token context so the longest profile fits; keep this context size and the bounded output lengths identical across candidates. The application runtime may still use its separate 4,096-token default.

## Output and interpretation

Reports are written to artifacts/ai-benchmark/ and are ignored by Git. Preserve the JSON report locally and include its measurements in the candidate comparison. A run with zero or unavailable RSS samples is failed, not measured.

The report records:

- Model tag, digest, package size, Ollama version, CPU model, logical cores, RAM, and free disk space.
- Cold and warm wall time, load time, prompt-evaluation time, generation time, token counts, and output tokens per second.
- Sampled peak RSS for Ollama server and runner processes.
- CPU-only confirmation from ollama ps.
- Per-profile summaries, failures, and the exact runtime configuration.

A status of measured means the script collected all requested measurements without request errors, exceeded-memory events, or detected GPU use. It does not mean the model passed the research quality evaluation or is approved as the default. A failed run must be retained and explained; do not hide it by reducing prompt sizes or changing the memory ceiling.

The RSS sampler polls every 100 ms, so it may miss short-lived peaks. Treat a reported value near the 8 GiB ceiling conservatively and inspect the system during the run. If the system starts swapping heavily or becomes unstable, stop the benchmark and record the failure.

## No model selected yet

The benchmark harness is preparation only. It does not choose a default model. Selection requires both a passing resource report and a passing evidence-grounded evaluation using the fixed cases in evaluation-cases.json.
