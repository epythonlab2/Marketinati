# Local model candidate shortlist

This is a benchmark shortlist, not a final model selection. One candidate has now been measured on the Linux reference computer. No default is approved until the evidence-grounded quality evaluation and license review are complete.

## First-pass candidates

| Candidate tag | Published Ollama package size | License shown by the model publisher | Reason to include |
| --- | ---: | --- | --- |
| qwen3.5:4b | 3.3-4.0 GB | Apache 2.0 | Current 4B-class candidate with a manageable published package size and text support. |
| qwen3:4b-instruct | 2.5 GB | Apache 2.0 | Smaller 4B-class baseline with a Q4_K_M package. |
| qwen3.5:2b | 2.7-3.1 GB | Verify the exact tag license before use | Smaller fallback candidate if the 4B options exceed the resource or latency budget. |
| llama3.2:3b | 2.0 GB | Meta Llama 3.2 Community License | Optional comparison only after confirming that the license terms fit the intended use. |

Published package size is not runtime memory usage. Context KV cache, runtime allocations, model loading, and the Ollama server add memory. All candidates must be measured with the same 8,192-token context and the 8 GiB process-tree RSS ceiling.

## Measured candidate

### llama3.2:latest

- Status: performance measured; not approved as the default.
- Exact model identity: 3.2B parameters, GGUF, Q4_K_M.
- Digest: `a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72`.
- Download size: 2,019,393,189 bytes.
- Runtime: Ollama 0.32.3, Linux, Intel Core i5-6200U @ 2.30 GHz, 4 logical CPUs, approximately 15.5 GiB RAM.
- Context: 8,192 tokens; sequential concurrency of one.
- Trials: 3 cold and 5 warm for each of four profiles (32 total).
- Result: all 32 trials completed; CPU-only and resource checks passed.
- Maximum sampled Ollama RSS: 3,121.03 MiB (approximately 3.05 GiB), below the 8 GiB ceiling.
- Slowest measured workload: long-context synthesis, 375.11-second cold median and 51.43-second warm median.
- License: not captured in the benchmark report; verify the exact tag's applicable license and terms before adoption.
- Quality: not evaluated by this performance benchmark. Evidence-grounding and structured-output evaluation remains required.

The tested tag is `llama3.2:latest`. Do not silently equate it with the separately listed `llama3.2:3b` tag; retain the exact tested tag and digest when reproducing this result.

Full measurements and limitations are recorded in [performance-budget.md](performance-budget.md). The raw report is retained locally under the Git-ignored `artifacts/ai-benchmark/` directory.

## Deferred or excluded candidates

- gemma4:e2b is deferred from the first pass. The current Ollama tag page lists a 4.6-7.5 GB package range; this leaves too little predictable headroom under the 8 GiB runtime/model ceiling without actual measurements.
- qwen3.5:9b is deferred because its published 6.6-7.6 GB package range is already close to the ceiling.
- qwen4:35b-a3b is excluded from this hardware target because the listed package is approximately 37 GB.
- Any cloud tag or hosted model is excluded. The project is local-only and has no paid inference budget.

## Selection rules

1. Download only exact tags that the project owner approves for benchmarking.
2. Record the tag, digest, quantization, package size, license, and source URL.
3. Use identical context and output-token settings for every candidate.
4. Run the cold/warm benchmark and preserve the machine-readable report.
5. Run every candidate through the versioned evidence-grounding evaluation cases.
6. Select no default if no candidate meets both quality and resource criteria.

## Sources

- Qwen 3.5 tags and package sizes: https://ollama.com/library/qwen3.5/tags
- Qwen 3.5 4B tag details and Apache 2.0 license: https://ollama.com/library/qwen3.5:4b
- Qwen 3 4B instruct tag details: https://ollama.com/library/qwen3:4b-instruct
- Llama 3.2 model sizes and supported use cases: https://ollama.com/library/llama3.2
- Gemma 4 tag sizes: https://ollama.com/library/gemma4/tags
- Qwen 4 model size: https://ollama.com/library/qwen4
