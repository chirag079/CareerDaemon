# CareerDaemon

A local-first AI job-hunting command centre. CareerDaemon discovers and verifies entry-level opportunities, ranks disclosed compensation, compares vacancies against a candidate profile, prepares tailored application materials, and tracks human-approved applications.

## Product principles

- Local inference first; hosted models are used selectively.
- Every opportunity retains its original source URL and verification evidence.
- Disclosed compensation is kept separate from estimates; missing salary is never invented.
- Resume facts must be grounded in the user's immutable master profile.
- No duplicate applications.
- Human approval is required before submitting an application.
- No CAPTCHA bypass, unauthorized scraping, credential sharing, or evasion of site access controls.
- API keys and personal documents never belong in Git.

## Architecture

| Area | Selection |
|---|---|
| API | FastAPI |
| Orchestration | LangGraph (workflow phase) |
| Local LLM | Ollama, Qwen3 8B |
| Hosted reasoning | Groq, GPT-OSS-120B |
| Critical review | OpenAI Responses API, GPT-6 Luna |
| Higher-reasoning escalation | OpenAI GPT-6.1 Terra |
| Embeddings | Ollama Nomic Embed Text |
| Database | PostgreSQL + pgvector (persistence phase) |
| Browser assistance | Playwright, permitted workflows only |
| Frontend | React + Vite (dashboard phase) |
| Scheduling | macOS launchd (scheduler phase) |

OpenAI's current standard API pricing is configurable in `.env`; defaults are set for GPT-6 Luna ($0.10/M input, $0.50/M output) and GPT-6.1 Terra ($1/M input, $5/M output). The application uses a persistent SQLite reservation ledger to enforce the configured monthly INR budget before making paid requests. Provider billing remains authoritative. See the [official OpenAI pricing page](https://developers.openai.com/api/docs/pricing).

Groq's GPT-OSS-120B adapter uses the current `max_completion_tokens` parameter. Provider model identifiers and rate limits can change; verify them against provider documentation before setup.

## Repository status

The current development branch adds:
- Typed application settings and environment validation.
- Ollama, Groq and OpenAI provider adapters.
- Task-based routing with provider fallback.
- Persistent OpenAI monthly budget reservations and spend tracking.
- Validated job and salary schemas.
- Deterministic annual compensation comparison (currency conversion rates must be supplied by a trusted source).
- Initial tests and GitHub Actions CI.

The following remain planned: persistent profile and match APIs, broader source discovery, source verification, resume document generation, recruiter intelligence, human-approved application assistance, follow-up tracking, dashboard, scheduling and end-to-end evaluation.

## Local setup (macOS)

### Prerequisites

- Python 3.12
- Git
- Ollama
- Docker Desktop (optional, for the bundled pgvector PostgreSQL service)
- Node.js LTS (introduced in the frontend phase)

### Clone and install

```bash
git clone https://github.com/chirag079/CareerDaemon.git
cd CareerDaemon
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
cp .env.example .env
```

### Start PostgreSQL

The repository includes a local pgvector-backed PostgreSQL service:

```bash
docker compose up -d postgres
```

Set a private `POSTGRES_PASSWORD` and matching `DATABASE_URL` in `.env` before starting it. If Docker is unavailable, install PostgreSQL 16 and the pgvector extension separately.

Apply the initial schema:

```bash
alembic upgrade head
```

### Pull local models

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama serve
```

The 8B model is the starting point for a 16 GB unified-memory Mac. Avoid loading multiple large models concurrently.

### Configure optional hosted providers

Edit `.env` locally:
- `GROQ_API_KEY` enables Groq fallback.
- `OPENAI_API_KEY` enables paid critical review.
- `OPENAI_MONTHLY_BUDGET_INR` sets the application-level monthly cap.

Never commit `.env`, real credentials, browser cookies, or personal resume files.

### Run the API

```bash
uvicorn careerdemon.main:app --reload --host 127.0.0.1 --port 8000
```

Useful endpoints:
- `GET /health`
- `GET /ready`
- `GET /api/v1/system/models`
- `GET /api/v1/system/budget`
- `POST /api/v1/jobs/discover` (configured public Greenhouse/Lever board identifiers)
- `GET /api/v1/jobs`

### Run checks

```bash
ruff check backend
pytest -q
```

## Target job preferences

- India: onsite, hybrid, or remote.
- Outside India: remote only.
- Target families: Forward Deployed Engineer, Applied AI Engineer, GenAI Engineer, AI Engineer, entry-level AI/ML, Software Engineer I/SDE-1, Python Backend Engineer, and AI Product Engineer.
- Experience: fresher/graduate/entry-level, including suitable 0–2 year roles.

These are configurable preferences, not hard-coded eligibility guarantees.

## Safety and reliability

CareerDaemon is an assistant, not a guaranteed autonomous application system. Source access depends on each site's terms and available interfaces. Login-gated or CAPTCHA-protected steps are handed back to the user. Application submission stays approval-gated.

A local schedule only runs while the Mac is awake and connected. Missed runs should be caught up after the machine wakes; exact-time execution while powered off is not possible.
