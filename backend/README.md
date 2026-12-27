# Marketly backend

The backend is a local FastAPI application managed with `uv`.

## Requirements

- Python 3.11 or newer
- `uv`

## Setup

From the repository root:

```bash
uv sync --all-groups
```

## Run the API

```bash
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The API is available at `http://127.0.0.1:8000`. Interactive documentation is at `/docs` and the process health endpoint is `/health`.

The health endpoint intentionally does not require PostgreSQL or Ollama. Database and AI service checks will be added when those integrations are implemented.

## Verify

```bash
uv run pytest
uv run ruff check .
```
