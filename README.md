# Marketinati

**AI-powered market research**

Marketinati helps entrepreneurs, businesses, and researchers understand markets and make better business decisions. It is being developed to research permitted public information, identify customer problems, examine market demand, study competitors, and produce evidence-linked market research reports.

## Planned capabilities

- Discover business opportunities across industries and locations.
- Identify customer needs, problems, and expectations.
- Research public demand signals and market trends.
- Analyze competitors, products, services, and pricing.
- Assess potential market gaps using traceable evidence.
- Produce structured reports with sources, dates, confidence, and limitations.

## Technology

| Area | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS |
| Backend | Python, FastAPI |
| Database | PostgreSQL, SQLAlchemy 2.x, asyncpg, Alembic migrations |
| Local AI runtime | Ollama (planned integration) |
| Data analysis and machine learning | Pandas, NumPy, Scikit-learn (planned) |
| Charts | Recharts (planned) |

The project prioritizes free and open-source tools and local development. Paid APIs, subscriptions, commercial datasets, and paid hosting are not required.

## Getting started

These instructions are for contributors setting up Marketinati locally. The commands below use a Linux/macOS shell. Windows contributors can use WSL or adapt the commands for PowerShell.

### 1. Install prerequisites

Install:

- **Git**
- **Python 3.11 or newer**
- **uv** for Python environment and dependency management. Installation instructions: [uv documentation](https://docs.astral.sh/uv/getting-started/installation/)
- **Node.js 22 or newer** and npm: [Node.js downloads](https://nodejs.org/)
- **PostgreSQL** for database development. It is not required just to start the current API health endpoint.
  
Ollama is planned for a later milestone and is not needed for the current setup.

Check your tools:

```bash
git --version
python3 --version
uv --version
node --version
npm --version
```

### 2. Fork and clone the repository

1. Open [Marketinati on GitHub](https://github.com/epythonlab2/Marketinati).
2. Select **Fork** and create a fork under your GitHub account.
3. Clone your fork. Replace `YOUR_GITHUB_USERNAME` with your GitHub username:

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/Marketinati.git
cd Marketinati
```

4. Add the original repository as the upstream remote:

```bash
git remote add upstream https://github.com/epythonlab2/Marketinati.git
git remote -v
```

### 3. Create a contribution branch

Start from the latest upstream `main`:

```bash
git fetch upstream
git switch main
git merge --ff-only upstream/main
git push origin main
git switch -c contrib/short-description
```

Use a short, descriptive branch name. For example: `contrib/improve-readme`.

### 4. Configure the backend

From the repository root:

```bash
cp .env.example .env
uv sync --all-groups
```

The example environment file contains local placeholder values. Never commit `.env` or put passwords, tokens, or other secrets in Git.

The current API health endpoint can run without a PostgreSQL server. When working on database functionality, install and start PostgreSQL, create a local database and user, then set `DATABASE_URL` in `.env`:

```dotenv
DATABASE_URL=postgresql+asyncpg://marketinati:YOUR_LOCAL_PASSWORD@127.0.0.1:5432/marketinati
```

For example, a PostgreSQL administrator can create the local role and database with:

```sql
CREATE USER marketinati WITH PASSWORD 'replace-with-a-local-password';
CREATE DATABASE marketinati OWNER marketinati;
```

Use a strong local password and keep it only in your local `.env` file.

Apply the version-controlled PostgreSQL schema from the repository root:

```bash
uv run alembic upgrade head
uv run alembic current
```

To verify that the database schema matches the SQLAlchemy models:

```bash
uv run alembic check
```

Only test downgrade/reapply against a disposable development database because
downgrading to `base` drops the application tables:

```bash
uv run alembic downgrade base
uv run alembic upgrade head
```

### 5. Start the backend

From the repository root:

```bash
uv run uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

The API is available at:

- Health check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- Interactive API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

Keep this terminal open while developing the frontend.

### 6. Install and start the frontend

Open a second terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open the local URL printed by Vite, normally [http://127.0.0.1:5173](http://127.0.0.1:5173).

The frontend environment file points the app to the local API:

```dotenv
VITE_API_BASE_URL=http://127.0.0.1:8000
```

### 7. Run checks before submitting changes

From the repository root, run backend checks:

```bash
uv run ruff check .
uv run pytest
uv run alembic history
```

Migration commands require a configured PostgreSQL database. The baseline
unit tests do not require a running database.

From the `frontend/` directory, run frontend checks:

```bash
npm run lint
npm run build
```

Fix any failures introduced by your changes before opening a pull request. The baseline backend tests do not require a running PostgreSQL server.

## Contributing

Contributions are welcome, especially focused improvements to documentation, tests, reliability, accessibility, and the approved MVP features.

1. Check the [open issues](https://github.com/epythonlab2/Marketinati/issues) before starting. For a substantial change, discuss the approach in an issue first so work is not duplicated.
2. Keep changes focused and consistent with the existing architecture and project scope.
3. Add or update tests and documentation when appropriate.
4. Run the relevant backend and frontend checks listed above.
5. Push your contribution branch to your fork:

```bash
git add .
git commit -m "Describe your change"
git push -u origin contrib/short-description
```

6. Open a pull request from your fork's contribution branch to `epythonlab2/Marketinati:main`. Explain what changed, why it is needed, and which checks you ran. Link the related issue when one exists.

Do not include secrets, personal data, private datasets, generated model files, or unrelated formatting changes in a pull request. Do not add dependencies or external services without explaining why they are needed and confirming they fit the free, local-first project constraints.

## Research integrity

Marketinati must distinguish verified facts from interpretation, estimates, hypotheses, and unknowns. Findings should include source references, dates, supporting evidence, confidence, and limitations where available. The application must not present unsupported estimates or AI-generated claims as confirmed market facts. Use only public information that may lawfully and permissibly be collected. Do not bypass logins, paywalls, robots restrictions, rate limits, or website terms.

## Project scope and status

The MVP is local-first and single-user. It is not currently a hosted SaaS product and does not include user accounts or multi-user collaboration. Development follows the approved scope and milestone roadmap in the GitHub issues.

## License

No open-source license has been selected yet. Until a license is approved and added to the repository, reuse and redistribution permissions should not be assumed. If you have questions about licensing before contributing, open an issue for discussion.
