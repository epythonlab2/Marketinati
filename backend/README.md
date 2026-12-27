# Marketinati backend

The backend is a local FastAPI application managed with `uv`.

## Requirements

- Python 3.11 or newer
- `uv`
- Local PostgreSQL for database-backed features

## Setup

From the repository root:

```bash
uv sync --all-groups
cp .env.example .env
```

Set the local PostgreSQL connection in `.env`:

```dotenv
DATABASE_URL=postgresql+asyncpg://marketinati:your-local-password@127.0.0.1:5432/marketinati
```

Do not commit `.env` or share database credentials.

## Run the API

```bash
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The API is available at `http://127.0.0.1:8000`. Interactive documentation is at `/docs` and the process health endpoint is `/health`.

The health endpoint intentionally does not require PostgreSQL or Ollama. Database-backed routes will use the async session dependency when introduced.

## Verify

```bash
uv run pytest
uv run ruff check .
```
