"""FastAPI application entry point."""

from dataclasses import asdict
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon import __version__
from careerdemon.config import Settings, get_settings
from careerdemon.database.health import check_database_connection
from careerdemon.database.models import CandidateProfile, JobPosting
from careerdemon.database.session import get_db
from careerdemon.models.budget import BudgetLedger
from careerdemon.models.contracts import ModelRequest, ModelResponse
from careerdemon.models.providers import build_providers
from careerdemon.models.service import ModelService
from careerdemon.repositories.candidates import CandidateRepository
from careerdemon.repositories.jobs import JobPostingRepository
from careerdemon.schemas.candidates import (
    CandidateProfileCreate,
    CandidateProfileRead,
    CandidateProfileUpdate,
    CandidateSkillInput,
    CandidateSkillRead,
)
from careerdemon.schemas.jobs import JobIngestRequest, JobIngestResult, JobPostingRead
from careerdemon.services.candidates import get_candidate_with_skills, replace_candidate_skills
from careerdemon.services.jobs import ingest_job as ingest_job_record

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Local-first AI job discovery and application assistant.",
)


@lru_cache
def get_model_runtime() -> tuple[ModelService, BudgetLedger, dict[str, Any]]:
    """Construct model providers and the persistent spend ledger once per process."""
    runtime_settings: Settings = get_settings()
    ledger = BudgetLedger(
        runtime_settings.model_usage_db_path,
        monthly_budget_inr=runtime_settings.openai_monthly_budget_inr,
        warning_budget_inr=runtime_settings.openai_warning_budget_inr,
        timezone=runtime_settings.app_timezone,
    )
    providers = build_providers(runtime_settings, ledger)
    service = ModelService(runtime_settings, providers)
    return service, ledger, providers


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic liveness endpoint; does not expose secrets or provider details."""
    return {"status": "ok", "service": settings.app_name, "version": __version__}


@app.get("/ready", tags=["system"])
async def ready() -> dict[str, str]:
    """Report that the API process is ready; external providers are checked separately."""
    return {"status": "ready"}


@app.get("/api/v1/system/database", tags=["system"])
async def database_status() -> dict[str, Any]:
    """Check PostgreSQL connectivity without exposing connection credentials."""
    connected, error_type = check_database_connection()
    if connected:
        return {"status": "connected", "database": "postgresql"}
    return {"status": "unavailable", "error_type": error_type}


def _candidate_response(candidate: CandidateProfile) -> CandidateProfileRead:
    """Build a stable API response without exposing ORM association internals."""
    return CandidateProfileRead(
        id=candidate.id,
        full_name=candidate.full_name,
        email=candidate.email,
        headline=candidate.headline,
        profile_summary=candidate.profile_summary,
        master_resume_text=candidate.master_resume_text,
        target_roles=candidate.target_roles,
        preferred_countries=candidate.preferred_countries,
        preferred_work_modes=candidate.preferred_work_modes,
        skills=[
            CandidateSkillRead(
                name=entry.skill.name,
                proficiency_level=entry.proficiency_level,
                years_experience=entry.years_experience,
            )
            for entry in candidate.skills
        ],
        created_at=candidate.created_at,
        updated_at=candidate.updated_at,
    )


def _job_response(job: JobPosting) -> JobPostingRead:
    """Build a stable API response with readable company and source names."""
    return JobPostingRead(
        id=job.id,
        company_name=job.company.name if job.company else None,
        source_name=job.source.name if job.source else None,
        external_id=job.external_id,
        title=job.title,
        description_text=job.description_text,
        canonical_url=job.canonical_url,
        location=job.location,
        country=job.country,
        work_mode=job.work_mode,
        employment_type=job.employment_type,
        experience_min_years=job.experience_min_years,
        experience_max_years=job.experience_max_years,
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        salary_currency=job.salary_currency,
        posted_at=job.posted_at,
        first_seen_at=job.first_seen_at,
        last_verified_at=job.last_verified_at,
        status=job.status,
    )


@app.post(
    "/api/v1/candidates",
    response_model=CandidateProfileRead,
    status_code=status.HTTP_201_CREATED,
    tags=["candidates"],
)
def create_candidate(
    payload: CandidateProfileCreate,
    session: Annotated[Session, Depends(get_db)],
) -> CandidateProfileRead:
    """Create the canonical candidate profile used by matching and tailoring."""
    candidate = CandidateProfile(**payload.model_dump())
    try:
        CandidateRepository.create(session, candidate)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A candidate profile with this email already exists.",
        ) from exc

    saved = get_candidate_with_skills(session, candidate.id)
    return _candidate_response(saved)


@app.get(
    "/api/v1/candidates/{candidate_id}",
    response_model=CandidateProfileRead,
    tags=["candidates"],
)
def read_candidate(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> CandidateProfileRead:
    """Retrieve a candidate profile, including its normalized skills."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    return _candidate_response(candidate)


@app.patch(
    "/api/v1/candidates/{candidate_id}",
    response_model=CandidateProfileRead,
    tags=["candidates"],
)
def update_candidate(
    candidate_id: UUID,
    payload: CandidateProfileUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> CandidateProfileRead:
    """Update only the profile fields supplied by the caller."""
    candidate = CandidateRepository.get_by_id(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(candidate, field, value)

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A candidate profile with this email already exists.",
        ) from exc

    saved = get_candidate_with_skills(session, candidate_id)
    return _candidate_response(saved)


@app.put(
    "/api/v1/candidates/{candidate_id}/skills",
    response_model=CandidateProfileRead,
    tags=["candidates"],
)
def replace_candidate_skill_list(
    candidate_id: UUID,
    skills: list[CandidateSkillInput],
    session: Annotated[Session, Depends(get_db)],
) -> CandidateProfileRead:
    """Replace a candidate's skill list while reusing shared skill records."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    try:
        replace_candidate_skills(session, candidate, skills)
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Unable to save candidate skills.") from exc

    saved = get_candidate_with_skills(session, candidate_id)
    return _candidate_response(saved)


@app.post(
    "/api/v1/jobs/ingest",
    response_model=JobIngestResult,
    tags=["jobs"],
)
def ingest_job(
    payload: JobIngestRequest,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> JobIngestResult:
    """Create or refresh one normalized job while retaining source provenance."""
    try:
        job, created = ingest_job_record(session, payload)
        session.commit()
    except ValueError as exc:
        session.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Job conflicts with an existing record."
        ) from exc

    response.status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
    return JobIngestResult(created=created, job=_job_response(job))


@app.get(
    "/api/v1/jobs",
    response_model=list[JobPostingRead],
    tags=["jobs"],
)
def list_jobs(
    session: Annotated[Session, Depends(get_db)],
    country: str | None = None,
    work_mode: str | None = Query(default=None, pattern="^(onsite|hybrid|remote)$"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[JobPostingRead]:
    """List active jobs with optional location and work-mode filters."""
    jobs = JobPostingRepository.list_active(
        session,
        country=country,
        work_mode=work_mode,
        limit=limit,
        offset=offset,
    )
    return [_job_response(job) for job in jobs]


@app.get("/api/v1/system/providers", tags=["system"])
async def provider_status() -> dict[str, Any]:
    """List configured model providers without exposing credentials."""
    _, _, providers = get_model_runtime()
    return {
        "default_provider": "ollama",
        "providers": [
            {
                "name": name,
                "configured": True,
                "model": getattr(provider, "model", "unknown"),
            }
            for name, provider in providers.items()
        ],
    }


@app.get("/api/v1/system/openai-budget", tags=["system"])
async def openai_budget() -> dict[str, Any]:
    """Return the current month's OpenAI spend, reservations and remaining budget."""
    _, ledger, _ = get_model_runtime()
    return asdict(ledger.summary())


@app.post("/api/v1/models/generate", response_model=ModelResponse, tags=["models"])
async def generate_model_response(request: ModelRequest) -> ModelResponse:
    """Run a task through the configured model router.

    Keep the API bound to localhost. This endpoint intentionally has no user auth yet.
    """
    service, _, _ = get_model_runtime()
    try:
        return await service.generate(request)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
