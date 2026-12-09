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

## Initial architecture

| Area | Initial choice |
|---|---|
| API | FastAPI |
| Orchestration | LangGraph (introduced in workflow phase) |
| Local LLM | Ollama, Qwen3 8B |
| Hosted reasoning | Groq GPT-OSS-120B |
| Critical review | OpenAI API, selectively and behind budget guard |
| Embeddings | Ollama Nomic Embed Text |
| Database | PostgreSQL + pgvector |
| Browser assistance | Playwright, permitted workflows only |
| Frontend | React + Vite (later phase) |
| Scheduling | macOS launchd (later phase) |

Provider model identifiers, availability, and pricing can change. Configure the exact model names supported by your account in `.env`; do not assume a ChatGPT subscription is an API entitlement.

## Repository status

This first commit establishes the safe project foundation and configuration contracts. The discovery connectors, persistent database, model adapters, orchestration graph, frontend, and scheduled runs will be implemented and tested incrementally.

## Local setup (macOS)

### 1. Prerequisites

- Python 3.12
- Git
- Ollama
- PostgreSQL 16+ (local Homebrew install or Docker)
- Node.js LTS (when the frontend is introduced)

### 2. Create the environment

```bash
git clone https://github.com/chirag079/CareerDaemon.git
cd CareerDaemon
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

Install the backend dependencies after the backend package manifest is added in the next implementation step.

### 3. Configure local models

```bash
ollama pull qwen3:8b
ollama pull nomic-embed-text
ollama serve
```

The 8B model is the starting point for a 16 GB unified-memory Mac. Avoid loading multiple large models concurrently.

### 4. Configure secrets

```bash
cp .env.example .env
```

Edit `.env` locally. Keep real API keys out of commits, screenshots, logs, and issue descriptions.

## Target job preferences

- India: onsite, hybrid, or remote.
- Outside India: remote only.
- Target families: Forward Deployed Engineer, Applied AI Engineer, GenAI Engineer, AI Engineer, entry-level AI/ML, Software Engineer I/SDE-1, Python Backend Engineer, and AI Product Engineer.
- Experience: fresher/graduate/entry-level, including suitable 0–2 year roles.

These are configurable preferences, not hard-coded eligibility guarantees.

## Safety and reliability

CareerDaemon is an assistant, not a guaranteed autonomous application system. Source access depends on each site's terms and available interfaces. Login-gated or CAPTCHA-protected steps are handed back to the user. Application submission stays approval-gated.

## Development

Each phase should add tests and update this README. Do not enable twice-daily scheduling until discovery, deduplication, verification, and failure recovery are tested.
