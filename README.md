# CareerDaemon

A local-first AI job-hunting command centre. CareerDaemon discovers and verifies entry-level opportunities, ranks them by fresher compensation and profile fit, prepares tailored application materials, and tracks human-approved applications.

## Product principles

- Local inference first; hosted models are used selectively.
- Every opportunity retains its original source URL and verification evidence.
- Salary estimates are clearly distinguished from disclosed compensation.
- Resume facts must be grounded in the user's immutable master profile.
- No duplicate applications.
- Human approval is required before submitting an application.
- No CAPTCHA bypass, unauthorized scraping, credential sharing, or evasion of site access controls.
- API keys and personal documents never belong in Git.

## Architecture

| Area | Choice |
|---|---|
| API | FastAPI |
| Orchestration | LangGraph state graph for application packet preparation |
| Local LLM | Ollama, Qwen3 8B |
| Hosted reasoning | Groq GPT-OSS-120B |
| Critical review | OpenAI API, GPT-6 Luna, behind a monthly budget guard |
| Embeddings | Ollama Nomic Embed Text |
| Database | PostgreSQL + pgvector (application data); SQLite (temporary model spend ledger) |
| Browser assistance | Playwright, permitted workflows only |
| Frontend | React + Vite |
| Scheduling | macOS launchd |

Model identifiers and provider pricing can change. The OpenAI input/output rates in .env.example are defaults for GPT-6 Luna and must be reviewed against the official pricing page before changing models. Do not assume a ChatGPT subscription includes API credits.

## Phase 1: model infrastructure

Implemented:
- Async Ollama, Groq and OpenAI provider adapters.
- Local-first task routing.
- Bounded retry and fallback for transient provider failures.
- Persistent SQLite reservations to guard the OpenAI monthly budget.
- Token usage and estimated INR cost capture for OpenAI calls.
- Local API endpoints for provider configuration, budget status and model requests.
- Unit tests and GitHub Actions checks.

The OpenAI budget guard reserves a conservative worst-case request cost before sending the request. The usage ledger is stored at data/model_usage.sqlite3 by default and is ignored by Git. It will be migrated into the PostgreSQL database when the database phase is implemented.

## Phase 2: PostgreSQL database infrastructure

Implemented:
- SQLAlchemy 2.0 declarative models and timezone-aware timestamp mixin.
- PostgreSQL engine with connection health checks, pre-ping and configurable pool sizing.
- Request-scoped SQLAlchemy sessions for FastAPI.
- Candidate, job-posting and application repositories with transaction ownership left to the service layer.
- Idempotent application creation backed by a database uniqueness constraint.
- SQLite test-engine support with foreign-key enforcement enabled.
- Alembic environment and an explicit initial schema migration.
- Relational entities for candidate profiles, skills, companies, job sources, job postings and applications.
- Database constraints for canonical job URL deduplication and one application per candidate/job pair.
- Tests for schema registration, relationships, uniqueness constraints, session behavior, repositories and the Alembic migration on SQLite.

The first migration is named `0001_initial_schema`. Run `alembic upgrade head` only after PostgreSQL is installed, the database and role have been created, and `.env` contains a valid `DATABASE_URL`.

### Database setup (local PostgreSQL)

Create a local role and database (run from a PostgreSQL superuser account):

```sql
CREATE ROLE careerdemon WITH LOGIN PASSWORD 'replace_with_a_local_password';
CREATE DATABASE careerdemon OWNER careerdemon;
```

Then set the connection string in your local `.env`:

```dotenv
DATABASE_URL=postgresql+psycopg://careerdemon:replace_with_a_local_password@localhost:5432/careerdemon
```

Apply and inspect migrations:

```bash
alembic upgrade head
alembic current
```

For isolated database tests, the test suite uses in-memory SQLite. It does not connect to or modify your development PostgreSQL database.

## Local setup (macOS)

### 1. Prerequisites

- Python 3.12
- Git
- Ollama
- PostgreSQL 15+
- Node.js LTS (introduced with the frontend)

### 2. Clone and install

```bash
git clone https://github.com/chirag079/CareerDaemon.git
cd CareerDaemon
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### 3. Download local models

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama serve
```

Qwen3 8B is the initial model for a 16 GB unified-memory Mac. Avoid loading multiple large models concurrently.

### 4. Configure credentials

```bash
cp .env.example .env
```

Edit .env locally. Add GROQ_API_KEY and OPENAI_API_KEY only if you want those hosted providers enabled. Never commit .env.

The app defaults to Asia/Kolkata so the planned 08:00 and 18:00 searches use India Standard Time. Change APP_TIMEZONE if you prefer another local timezone.

### 5. Run checks and start the API

```bash
pytest -q
ruff check backend
uvicorn careerdemon.main:app --reload
```

The API binds only to a loopback address (`127.0.0.1`, `::1`, or `localhost`); non-loopback `APP_HOST` values are rejected. Browser write requests are restricted to the comma-separated `CORS_ALLOWED_ORIGINS` list (default: the local Vite origin on port 5173). Keep the API on localhost until authentication is implemented. This origin check is a browser boundary, not authentication: local processes and command-line clients can still call the API.

### 6. Verify the service

- GET http://127.0.0.1:8000/health
- GET http://127.0.0.1:8000/api/v1/system/database
- GET http://127.0.0.1:8000/api/v1/system/providers
- GET http://127.0.0.1:8000/api/v1/system/openai-budget
- POST http://127.0.0.1:8000/api/v1/models/generate

Example request body:

```json
{
  "task": "job_extraction",
  "system_prompt": "Extract facts. Return concise JSON.",
  "user_prompt": "A sample job description goes here.",
  "max_output_tokens": 500
}
```

The generation endpoint is for local development and has no authentication yet. Do not expose it to a public network.

## Target job preferences

- India: onsite, hybrid, or remote.
- Outside India: remote only.
- Target families: Forward Deployed Engineer, Applied AI Engineer, GenAI Engineer, AI Engineer, entry-level AI/ML, Software Engineer I/SDE-1, Python Backend Engineer, and AI Product Engineer.
- Experience: fresher/graduate/entry-level, including suitable 0–2 year roles.

These are configurable preferences, not hard-coded eligibility guarantees.

## Application preparation workflow: LangGraph

Implemented:
- A LangGraph workflow checks the candidate's deterministic fresher-fit score before generating materials.
- Matched jobs receive an evidence-grounded tailored resume draft and cover letter draft.
- Unmatched jobs stop before any model generation.
- Partial provider failures are returned as an incomplete packet with per-document errors; successful drafts remain reviewable.
- Draft generation does not create an application record or mutate the candidate profile.
- One explicit approval endpoint validates both drafts against the current profile and saves both documents atomically to an existing application.
- Application status is not changed and no application is submitted automatically.

Generate a packet:

```http
POST /api/v1/candidates/{candidate_id}/jobs/{job_id}/application-packet
```

Approve and save both documents to an existing application:

```http
POST /api/v1/candidates/{candidate_id}/applications/{application_id}/packet/approve
```

The approval body requires `approved: true`, `resume_draft`, and `cover_letter_draft`. Both drafts must match the application candidate and job and retain their human-approval requirement. The workflow uses an in-memory graph for each invocation; it does not persist LangGraph checkpoints or run background jobs.

Install the workflow dependency with the normal project install command:

```bash
pip install -e ".[dev]"
```


## Phase 7: durable approval for application materials

Implemented:
- Application-question answers and recruiter outreach remain drafts until a human explicitly approves them.
- Approval revalidates every cited fact against the candidate's current approved profile.
- Approved answers and messages are stored as application materials with timestamps and can be listed later.
- Material records are scoped to the candidate's existing application and cascade-delete with it.
- Approval only saves content for review or copying; it never submits an application or sends a recruiter message.

Approve an answer or recruiter message:
```http
POST /api/v1/candidates/{candidate_id}/applications/{application_id}/application-answer/approve
POST /api/v1/candidates/{candidate_id}/applications/{application_id}/recruiter-message/approve
```

List approved materials:
```http
GET /api/v1/candidates/{candidate_id}/applications/{application_id}/materials
```

Apply the new `0003_application_materials` Alembic migration with `alembic upgrade head`.

## Safety and reliability

CareerDaemon is an assistant, not a guaranteed autonomous application system. Source access depends on each site's terms and available interfaces. Login-gated or CAPTCHA-protected steps are handed back to the user. Application submission stays approval-gated.

## Development

Each phase should add tests and update this README. Do not enable twice-daily scheduling until discovery, deduplication, verification, and failure recovery are tested.


## Phase 8: local React dashboard

The React + Vite frontend lives in `frontend/` and connects to the existing FastAPI API through a Vite development proxy.

### Start locally

Terminal 1 — start the backend from the repository root:

```bash
uv run uvicorn careerdemon.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

Terminal 2 — start the frontend:

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). The Vite proxy forwards `/api`, `/health`, and `/ready` to `http://127.0.0.1:8000`. Keep both services bound to localhost.

### Frontend capabilities

- Overview dashboard with application pipeline counts, recent activity, and match totals.
- Job discovery with keyword, country, work-mode, and role filters; match scores and reasons are shown when available.
- Application tracker with status updates across saved, applied, interview, offer, rejected, and withdrawn.
- Candidate profile editor for identity, summary, target roles, location/work-mode preferences, and master resume text.
- Approval centre for generating application answers and recruiter outreach, reviewing cited evidence, editing drafts, and explicitly saving approved material.
- Approved materials are listed against their application. The UI does not send recruiter messages or submit applications.

The candidate ID is stored in browser local storage for this local workspace. Clearing that key returns the app to first-time profile setup.

### Security boundary

This frontend is intended for local development only. The current API does not authenticate users. Do not expose the backend or frontend to a public network or deploy them publicly until authentication, authorization, CSRF protections where applicable, and production CORS/origin policy are implemented and reviewed.

## Application status history and local browser boundary

- The application detail workspace shows an append-only status timeline, including the initial saved event, subsequent status transitions, timestamps and notes.
- The API rejects browser write requests carrying an Origin outside `CORS_ALLOWED_ORIGINS`; requests without an Origin remain available for local CLI workflows.
- The server configuration rejects non-loopback bind addresses. Do not expose CareerDaemon publicly; origin checks do not replace authentication.
- If the frontend is served from another local development origin, add that exact origin to `CORS_ALLOWED_ORIGINS` in `.env` (comma-separated).


## Dashboard browser regression test

Phase 15 adds a Playwright Chromium smoke test for the core dashboard journey. It starts the Vite development server, intercepts API calls with deterministic in-memory fixtures, then verifies discovery, saving a job, opening the application workspace, and refreshing the status timeline after a status change.

Install the browser once and run the test from the repository root:

```bash
python -m playwright install chromium
pytest -q frontend/e2e
```

The test uses a local mock API and does not contact external job boards, model providers, or submit/send application materials. GitHub Actions runs this browser test and the production frontend build on relevant frontend changes.


## Phase 16: dashboard-managed ATS source registry

The Source registry workspace exposes the saved public ATS board registry in the React dashboard.

- Register Greenhouse, Lever and Ashby boards using the provider, company name, board slug, country, and optional company/careers URLs.
- View enabled state, last sync timestamp and last recorded source error.
- Enable or disable a board, remove a registry entry without deleting jobs already discovered, and sync all enabled boards.
- Inspect per-source fetched/created/updated counts and isolated errors from the latest sync.
- New browser regression coverage exercises registration, enable/disable, sync reporting and deletion against a deterministic mock API.

Board IDs are not guessed or discovered automatically in this phase. Obtain identifiers from the company's public ATS board URL and verify the URL before registering. The dashboard only calls the existing public Greenhouse, Lever and Ashby adapters; it does not scrape login-gated pages or send applications/messages.


## Phase 17: evidence-backed company ATS board discovery

Phase 17 introduces a review queue for discovering Greenhouse, Lever and Ashby boards from an explicitly supplied public company careers page.

- Inspect one public HTTP(S) careers page and extract only literal Greenhouse, Lever and Ashby board URL references present in its markup.
- Verify each extracted board identifier against the matching provider's public jobs API and record the HTTP response, published-job count, evidence excerpt and source page.
- Persist discovered candidates as pending review; repeated discoveries update pending evidence rather than creating duplicates.
- Promote a candidate into the existing discovery source registry only after provider verification and an explicit user action.
- Dismiss candidates without registering them. Unverified candidates cannot be promoted.

The feature does not guess board IDs, search arbitrary sites, crawl login-gated content, bypass access controls, or register discovered boards automatically. Careers-page input is restricted to public HTTP(S) URLs; local hostnames are rejected. Apply migration `0007_board_discovery_candidates` with `alembic upgrade head`.


## Phase 18: transparent fresher-fit matching

- Matching no longer rejects a job merely because the maximum of an experience range exceeds two years. A role is excluded on experience only when its stated minimum exceeds the fresher cap.
- Clearly senior/leadership titles and jobs with minimum experience above two years are returned in an explicit exclusion report with reasons; they are not silently dropped.
- Match explanations include role, skill, country, work-mode and disclosed experience evidence.
- The Discover workspace separates recommended matches, manual-review jobs, and jobs excluded by the deterministic fresher rules. Low match scores are not presented as eligibility rejections, and all active jobs remain in the searchable feed.
- The scoring method remains deterministic and heuristic; the score is an ordering aid, not a guarantee of qualification or hiring likelihood.


## Phase 19: multi-portal discovery and LinkedIn workflows

CareerDaemon now supports public job-board feeds from nine ATS providers:

- Greenhouse, Lever and Ashby
- SmartRecruiters, Workable and Recruitee
- Personio XML, Teamtailor RSS and Breezy HR JSON

Use the Source registry to register a company's public board identifier, enable/disable it, and sync enabled sources. The Find company boards workflow inspects a public careers page for literal ATS references, verifies the matching provider feed, and keeps candidates in the existing human-review queue. It never guesses board IDs. Provider failures are isolated per source.

The LinkedIn & portals workspace provides:
- Search links for LinkedIn Jobs and LinkedIn job-related Posts, using the candidate's role and location preferences.
- External portal search shortcuts for Indeed India, Naukri, Wellfound, Instahyre, Cutshort, Foundit, Remotive and Jobicy.
- Manual capture of a public job listing or hiring post URL plus its visible title/company/description into the normal job ingestion and matching pipeline.

**LinkedIn constraints:** LinkedIn does not expose an unrestricted public job-search API for this use case. CareerDaemon therefore opens LinkedIn in the user's own browser session and does not scrape authenticated pages, automate LinkedIn interactions, or bypass access controls. The Jobs search link does not select the Easy Apply-only filter; leave that filter unchecked in LinkedIn and choose the external **Apply** route when available. For Posts, switch the LinkedIn search type to Posts and select the Job posts content type. Manually verify every listing and application destination.

All portal imports remain reviewable. CareerDaemon does not submit applications or send recruiter messages automatically.

Three additional global remote-job feeds are also supported in the same registry: Remotive, Arbeitnow and Remote OK. Register each with board ID `all`; these feeds supply the actual employer name per posting and are not company-specific ATS boards.


## Phase 20: preserve external application destinations

The LinkedIn & portals manual-capture workflow now stores the original public posting URL and an optional external application URL separately in the job's `raw_payload`:

- `original_posting_url` preserves the LinkedIn post/listing or portal page used as the discovery source.
- `external_application_url` preserves the employer or ATS destination reached through the listing's Apply action.
- The destination is optional and must be an absolute HTTP(S) URL. CareerDaemon does not navigate to it, fill forms, upload documents or submit applications in this phase.
- The UI labels the external destination as optional and explicitly asks users to enter the employer/ATS Apply URL, not a guessed URL.
- The browser regression test verifies that both URLs survive ingestion as separate provenance fields.

This separation is a prerequisite for a future application-execution subsystem: the source page remains auditable while the actual application destination can be inspected and classified independently. It does not imply that the destination has been verified or that the application is complete.


## Phase 21: first-class application destinations

Employer/ATS Apply destinations are now first-class job data rather than JSON-only metadata.

- `job_postings.application_url` stores the destination independently from `canonical_url`, which remains the original listing or LinkedIn post.
- Ingestion promotes the legacy `raw_payload.external_application_url` value into the typed field, preserving Phase 20 manual captures.
- Discover cards show a distinct **External Apply** link when supplied. Saving a job to the tracker uses the employer/ATS URL by default while retaining the original listing link.
- The application detail view lets the user edit or clear the shared job destination. Existing tracker links that still point to the original/shared destination are refreshed; a user-customized per-application URL is not overwritten.
- `POST /api/v1/jobs/{job_id}/application-destination` accepts `{"application_url":"https://careers.example.com/jobs/123/apply"}`; pass `null` to clear the shared destination.
- URL validation rejects credentials, localhost, private/reserved IP addresses and single-label hostnames. Known ATS domains (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Recruitee, Personio, Teamtailor, Breezy HR, Workday, iCIMS, Oracle and SAP SuccessFactors) are labeled for convenience; unknown employer domains remain external sites for manual review.
- Domain recognition is not ownership verification, link verification or confirmation that a vacancy remains open. CareerDaemon does not fetch user-supplied destinations, navigate to them, fill forms, upload files or submit applications.

Apply migration `0008_job_application_destination` with `alembic upgrade head`. Regression coverage exercises destination links on job cards, default tracker routing and separate original-posting provenance.
