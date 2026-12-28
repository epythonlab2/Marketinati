# Marketinati local development

Marketinati is a local-first AI market research application. The approved MVP uses React + Vite, Python + FastAPI, PostgreSQL with SQLAlchemy and Alembic migrations, and a local AI runtime. It does not require a paid API, hosted database, or paid hosting service.

## Prerequisites

- Linux development environment.
- Python 3.11 or newer.
- uv for Python dependency and environment management.
- Node.js 22 or newer and npm.
- PostgreSQL for database-backed features.
- Ollama for the local AI milestone.

PostgreSQL is not required to start the API or use the process health endpoint. It is required for database-backed features.

## Repository setup

Clone the repository and enter its directory:

```bash
git clone https://github.com/epythonlab2/Marketinati.git
cd Marketinati
```

Copy the example environment file:

```bash
cp .env.example .env
```

Set `DATABASE_URL` in `.env` to your local PostgreSQL database. The expected SQLAlchemy URL format is:

```dotenv
DATABASE_URL=postgresql+asyncpg://marketinati:your-local-password@127.0.0.1:5432/marketinati
```

Create the local database and role using your PostgreSQL installation. Replace the example password with a local secret. Do not commit `.env` or put real passwords, API keys, tokens, or private data in Git.

Apply and inspect the schema from the repository root:

```bash
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

For a destructive downgrade/reapply check, use only a disposable database:

```bash
uv run alembic downgrade base
uv run alembic upgrade head
```

## Backend

Install the project and development dependencies:

```bash
uv sync --all-groups
```

Start the API from the repository root:

```bash
uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Check the health endpoint at `http://127.0.0.1:8000/health`. The process health endpoint does not require a database connection.

Run backend checks:

```bash
uv run ruff check .
uv run pytest
uv run alembic history
```

Alembic commands require a configured PostgreSQL database. The unit test suite
checks the migration chain and configuration without requiring PostgreSQL.

## Frontend

Install dependencies and start the development server:

```bash
cd frontend
npm install
npm run dev
```

Run frontend checks from the `frontend/` directory:

```bash
npm run lint
npm run build
```

The Vite development server binds to loopback by default.

## Hardware and AI limits

The initial development and inference target is Linux on an Intel Core i5 computer with 16 GB RAM. The approved AI memory budget is 8 GB, with one active inference at a time. Model choice and performance limits must be measured on the actual machine rather than guessed. Do not download or select a model until the model-evaluation milestone.

## Continuous integration

GitHub Actions runs backend linting and tests, plus frontend linting and production build checks, on pushes and pull requests to `main`. These baseline checks do not require PostgreSQL, Ollama, secrets, paid APIs, or hosted services.

## Local services planned for later milestones

- PostgreSQL: application data storage.
- Ollama: local model runtime, subject to model evaluation.
- FastAPI: backend API.
- Vite: frontend development server.

Keep local services bound to loopback unless a later, explicitly approved deployment plan requires otherwise.
