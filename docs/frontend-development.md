# Frontend Development

## Requirements

- Node.js 20.19+ or 22.12+
- npm

## Setup

From the repository root:

```bash
cd frontend
cp .env.example .env
npm install
```

The default API URL points to the local FastAPI server at
`http://127.0.0.1:8000`. Change `VITE_API_BASE_URL` in the local `.env`
file if the backend uses a different address. Do not commit local environment
files or secrets.

## Run locally

```bash
npm run dev
```

Vite binds to `127.0.0.1` and prints the local development URL.

## Verify

```bash
npm run lint
npm run build
npm run preview
```

The initial frontend is only an application shell. Product workflows and API
integration will be added in their approved implementation milestones.
