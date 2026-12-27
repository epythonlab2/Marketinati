# Marketinati local development

Marketinati is a local-first AI market research application. The approved MVP uses React + Vite, Python + FastAPI, PostgreSQL, and a local AI runtime. It does not require a paid API, hosted database, or paid hosting service.

## Current repository state

The repository contains the initial backend and frontend foundations. Product research workflows and integrations will be implemented in the approved milestones.

## Local configuration

1. Copy the root `.env.example` file to `.env`.
2. Replace the local PostgreSQL password placeholder with a password configured on your own machine.
3. Leave `OLLAMA_MODEL` empty until local model benchmarking selects a model that meets the approved quality and hardware limits.
4. Keep local services bound to loopback unless a later, explicitly approved deployment plan requires otherwise.

The example file contains placeholders only. Do not put real passwords, API keys, tokens, or private data in Git.

## Hardware baseline

The initial development and inference target is Linux on an Intel Core i5 computer with 16 GB RAM. The approved AI memory budget is 8 GB, with one active inference at a time. Model choice and performance limits must be measured on the actual machine rather than guessed.

## Local services

- PostgreSQL: application data storage.
- Ollama: local model runtime, subject to model evaluation.
- FastAPI: backend API.
- Vite: frontend development server.

Run the backend from the repository root with `uv run uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`.

Run the frontend with `cd frontend && npm install && npm run dev`.

Run backend checks with `uv run pytest` and `uv run ruff check .`. Run frontend checks from `frontend/` with `npm run lint` and `npm run build`.
