# Local AI runtime setup (Linux)

This guide prepares the target Linux computer for local model evaluation. It does not select or download a model. Model selection is gated on measured quality and resource use on the reference machine: Intel Core i5, 16 GB system RAM, CPU-only inference, a maximum 8 GB AI runtime/model memory budget, and one active inference at a time.

No paid account, hosted inference endpoint, or API key is required. Do not sign in to Ollama or use a :cloud model for Marketinati's local evaluation.

## 1. Install Ollama

Use the official Linux installation instructions: https://docs.ollama.com/linux.

Review the installer before executing it if you prefer not to pipe a downloaded script directly to a shell:

~~~bash
curl -fsSL https://ollama.com/install.sh -o ollama-install.sh
less ollama-install.sh
sh ollama-install.sh
~~~

Confirm that the CLI is available:

~~~bash
ollama --version
~~~

The standard Linux installer configures a system service on supported systemd distributions. Check it with:

~~~bash
systemctl status ollama
~~~

If Ollama was installed without a service, start it in a dedicated terminal:

~~~bash
ollama serve
~~~

Keep the service bound to its default loopback address. Marketinati expects a local endpoint at http://127.0.0.1:11434; do not expose the Ollama API to the public internet or an untrusted network.

## 2. Disable cloud features

To keep the runtime local-only, configure Ollama with OLLAMA_NO_CLOUD=1. On a systemd installation, create a service override:

~~~bash
sudo systemctl edit ollama
~~~

Add:

~~~ini
[Service]
Environment="OLLAMA_NO_CLOUD=1"
~~~

Apply the change and verify the service:

~~~bash
sudo systemctl daemon-reload
sudo systemctl restart ollama
systemctl status ollama
~~~

The official Ollama FAQ documents this setting and requires a restart after changing it: https://docs.ollama.com/faq.

## 3. Verify the local service

Check that the local API responds:

~~~bash
curl --fail http://127.0.0.1:11434/api/tags
~~~

An empty model list is acceptable before the benchmark. It confirms that the service is reachable without committing to a model.

Useful inspection commands:

~~~bash
ollama list
ollama ps
journalctl -u ollama -n 100 --no-pager
~~~

- ollama list shows downloaded models.
- ollama ps shows models currently loaded in memory.
- journalctl shows service logs.

## 4. Model download policy

Do not run ollama pull for an arbitrary model yet. Candidate selection must be based on the repeatable benchmark and quality cases in issues #115, #119, and #153. A model must fit the 8 GB runtime/model memory ceiling and pass evidence-grounding and structured-output tests. Published parameter counts or quantization labels are not substitutes for measurements on the target computer.

After a candidate is approved, download only the exact model identifier and quantization recorded in the benchmark report:

~~~bash
ollama pull <approved-model-and-tag>
ollama show <approved-model-and-tag>
~~~

Keep at least the model's download size plus working space available on disk. The standard Linux service stores model data under the Ollama service account; consult the official FAQ before changing model storage paths: https://docs.ollama.com/faq.

## 5. Marketinati configuration

After the provider-neutral configuration in this Phase 04 branch is available, configure the backend using the following local values in the untracked .env file:

~~~dotenv
AI_PROVIDER=ollama
AI_MODEL=
AI_BASE_URL=http://127.0.0.1:11434
AI_TIMEOUT=60
AI_MAX_RETRIES=2
AI_CONTEXT_SIZE=4096
AI_TEMPERATURE=0.2
~~~

Leave AI_MODEL empty until the benchmark selects the default. AI_API_KEY is not needed for a local Ollama server. Never put credentials in source control or frontend environment variables.

The API process must remain able to start and serve non-AI endpoints if Ollama is stopped or not installed. Provider availability is checked only when an AI operation is requested, not during module import or application startup.

## 6. Updating and troubleshooting

Update Ollama on Linux using its official installer:

~~~bash
curl -fsSL https://ollama.com/install.sh | sh
sudo systemctl restart ollama
~~~

Check service state and recent logs:

~~~bash
systemctl status ollama
journalctl -u ollama -n 100 --no-pager
~~~

If the local endpoint is unavailable, confirm the service is running and listening on loopback. If inference is slow or memory use approaches the budget, stop the evaluation, unload the model with ollama stop <model>, and record the failure rather than increasing the memory limit or switching to a cloud model.

## References

- Ollama Linux installation and service management: https://docs.ollama.com/linux
- Ollama local FAQ, cloud disabling, model storage, and CPU/GPU status: https://docs.ollama.com/faq
- Ollama quickstart and local API examples: https://docs.ollama.com/quickstart
