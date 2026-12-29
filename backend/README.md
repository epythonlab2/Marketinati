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

The API is available at `http://127.0.0.1:8000`. Interactive documentation is at `/docs`.

## Health and readiness

- `GET /health` reports process health only. It remains available when PostgreSQL is not configured or is unavailable.
- `GET /api/v1/health/ready` checks PostgreSQL readiness with a lightweight `SELECT 1`. It returns HTTP 503 when the database is not configured or cannot be reached. The response never includes connection details or credentials.

The application creates the async SQLAlchemy engine during startup only when `DATABASE_URL` is configured. It disposes of the engine during shutdown. Each database request receives its own `AsyncSession`, which is closed after the request.

## API errors

Expected application errors and request validation errors use this response envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": [
      {
        "location": ["query", "limit"],
        "message": "Input should be a valid integer.",
        "type": "int_parsing"
      }
    ]
  }
}
```

The `details` property is optional for application errors. Validation responses omit submitted input values to avoid echoing potentially sensitive data. Unexpected server errors are not exposed to clients.

## Verify

```bash
uv run ruff check .
uv run pytest
```
