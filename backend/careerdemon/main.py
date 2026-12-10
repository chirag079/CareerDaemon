"""FastAPI application entry point."""

from dataclasses import asdict
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Any
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Query, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.responses import Response as FileResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon import __version__
from careerdemon.api.application_destinations import router as application_destination_router
from careerdemon.api.board_discovery import router as board_discovery_router
from careerdemon.api.discovery import router as discovery_router
from careerdemon.api.recruiter_intelligence import router as recruiter_intelligence_router
from careerdemon.config import Settings, get_settings
from careerdemon.database.health import check_database_connection
from careerdemon.database.models import (
    Application,
    ApplicationMaterial,
    ApplicationStatusEvent,
    CandidateProfile,
    JobPosting,
)
from careerdemon.database.session import get_db
from careerdemon.models.budget import BudgetLedger
from careerdemon.models.contracts import ModelRequest, ModelResponse
from careerdemon.models.providers import build_providers
from careerdemon.models.service import ModelService
from careerdemon.repositories.applications import ApplicationRepository
from careerdemon.repositories.candidates import CandidateRepository
from careerdemon.repositories.jobs import JobPostingRepository
from careerdemon.schemas.application_packet import ApplicationPacketRead
from careerdemon.schemas.application_preparation import (
    ApplicationAnswerApprovalRequest,
    ApplicationAnswerDraft,
    ApplicationAnswerRequest,
    ApplicationMaterialRead,
    RecruiterMessageApprovalRequest,
    RecruiterMessageDraft,
    RecruiterMessageRequest,
)
from careerdemon.schemas.application_status_history import ApplicationStatusEventRead
from careerdemon.schemas.applications import (
    ApplicationCreate,
    ApplicationPacketApprovalRequest,
    ApplicationRead,
    ApplicationUpdate,
    CoverLetterApprovalRequest,
    ResumeApprovalRequest,
)
from careerdemon.schemas.candidates import (
    CandidateProfileCreate,
    CandidateProfileRead,
    CandidateProfileUpdate,
    CandidateSkillInput,
    CandidateSkillRead,
)
from careerdemon.schemas.cover_letter import CoverLetterDraft
from careerdemon.schemas.jobs import (
    GreenhouseSyncRequest,
    JobIngestRequest,
    JobIngestResult,
    JobPostingRead,
    JobSyncResult,
    LeverSyncRequest,
)
from careerdemon.schemas.matching import (
    JobExclusionRead,
    JobMatchListRead,
    JobMatchRead,
)
from careerdemon.schemas.resume_analysis import ResumeAnalysisResult
from careerdemon.schemas.resume_review import ResumeReviewApplyRequest
from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft
from careerdemon.services.application_destination import (
    classify_application_destination,
    normalize_application_url,
)
from careerdemon.services.application_packet import prepare_application_packet
from careerdemon.services.application_preparation import (
    ApplicationPreparationError,
    _validate_evidence,
    generate_application_answer,
    generate_recruiter_message,
)
from careerdemon.services.ats import fetch_greenhouse_jobs, fetch_lever_jobs
from careerdemon.services.candidates import get_candidate_with_skills, replace_candidate_skills
from careerdemon.services.cover_letter import (
    CoverLetterError,
    generate_cover_letter,
    render_cover_letter_text,
)
from careerdemon.services.jobs import ingest_job as ingest_job_record
from careerdemon.services.matching import get_candidate_job_matches
from careerdemon.services.resume_analysis import ResumeAnalysisError, analyze_resume
from careerdemon.services.resume_pdf import ResumePdfRenderError, render_resume_pdf
from careerdemon.services.resume_tailoring import (
    ResumeTailoringError,
    tailor_resume,
    validate_resume_draft,
)
from careerdemon.services.resumes import ResumeParsingError, extract_resume_text

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version=__version__,
    description="Local-first AI job discovery and application assistant.",
)
app.include_router(discovery_router)
app.include_router(application_destination_router)
app.include_router(board_discovery_router)
app.include_router(recruiter_intelligence_router)

allowed_browser_origins = tuple(
    origin.strip() for origin in settings.cors_allowed_origins.split(",") if origin.strip()
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(allowed_browser_origins),
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=False,
)

@app.middleware("http")
async def reject_untrusted_browser_origins(request, call_next):
    """Reject cross-origin browser writes while keeping local CLI/API clients usable."""
    origin = request.headers.get("origin")
    is_write = request.method not in {"GET", "HEAD", "OPTIONS"}
    if is_write and origin and origin not in allowed_browser_origins:
        return JSONResponse(status_code=403, content={"detail": "Untrusted browser origin."})
    return await call_next(request)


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
        experience=candidate.experience,
        education=candidate.education,
        projects=candidate.projects,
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
    """Build a stable API response with company, source and destination metadata."""
    raw_destination = job.application_url or (job.raw_payload or {}).get(
        "external_application_url"
    )
    try:
        application_url = normalize_application_url(raw_destination)
    except ValueError:
        application_url = None
    destination_info = classify_application_destination(application_url)
    return JobPostingRead(
        id=job.id,
        company_name=job.company.name if job.company else None,
        source_name=job.source.name if job.source else None,
        external_id=job.external_id,
        title=job.title,
        description_text=job.description_text,
        canonical_url=job.canonical_url,
        application_url=application_url,
        application_provider=destination_info["application_provider"],
        application_destination_type=destination_info["application_destination_type"],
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
        verification_status=job.verification_status,
        verification_http_status=job.verification_http_status,
        verification_note=job.verification_note,
        verification_checked_at=job.verification_checked_at,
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


@app.post(
    "/api/v1/candidates/{candidate_id}/resume",
    response_model=CandidateProfileRead,
    tags=["resumes"],
)
async def upload_candidate_resume(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile, File()],
) -> CandidateProfileRead:
    """Extract and store a candidate's master resume text from PDF or DOCX."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    content = await file.read(5 * 1024 * 1024 + 1)
    try:
        resume_text = extract_resume_text(file.filename or "", content)
    except ResumeParsingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()

    candidate.master_resume_text = resume_text
    session.commit()
    saved = get_candidate_with_skills(session, candidate_id)
    return _candidate_response(saved)


@app.post(
    "/api/v1/candidates/{candidate_id}/resume/analyze",
    response_model=ResumeAnalysisResult,
    tags=["resumes"],
)
async def analyze_candidate_resume(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> ResumeAnalysisResult:
    """Analyze stored resume text and return a reviewable structured extraction."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    if not candidate.master_resume_text:
        raise HTTPException(
            status_code=409,
            detail="Upload a resume before requesting resume analysis.",
        )

    model_service, _, _ = get_model_runtime()
    try:
        analysis, provider, model = await analyze_resume(
            model_service, candidate.master_resume_text
        )
    except ResumeAnalysisError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Resume analysis provider is unavailable.",
        ) from exc

    return ResumeAnalysisResult(
        candidate_id=candidate_id,
        analysis=analysis,
        provider=provider,
        model=model,
        source_text_length=len(candidate.master_resume_text),
    )


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/resume-tailor",
    response_model=ResumeTailoringDraft,
    tags=["resumes"],
)
async def tailor_candidate_resume(
    candidate_id: UUID,
    job_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> ResumeTailoringDraft:
    """Generate an evidence-checked, one-page resume draft without saving it."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    model_service, _, _ = get_model_runtime()
    try:
        return await tailor_resume(model_service, candidate, job)
    except ResumeTailoringError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Resume tailoring provider is unavailable.",
        ) from exc


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/application-answer",
    response_model=ApplicationAnswerDraft,
    tags=["applications"],
)
async def draft_application_answer(
    candidate_id: UUID,
    job_id: UUID,
    payload: ApplicationAnswerRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationAnswerDraft:
    """Draft an evidence-grounded answer to one application question; never submit it."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    model_service, _, _ = get_model_runtime()
    try:
        return await generate_application_answer(model_service, candidate, job, payload)
    except ApplicationPreparationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Application answer generation provider is unavailable.",
        ) from exc


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/recruiter-message",
    response_model=RecruiterMessageDraft,
    tags=["applications"],
)
async def draft_recruiter_message(
    candidate_id: UUID,
    job_id: UUID,
    payload: RecruiterMessageRequest,
    session: Annotated[Session, Depends(get_db)],
) -> RecruiterMessageDraft:
    """Draft recruiter outreach for review; never send it automatically."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    model_service, _, _ = get_model_runtime()
    try:
        return await generate_recruiter_message(model_service, candidate, job, payload)
    except ApplicationPreparationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Recruiter message generation provider is unavailable.",
        ) from exc


@app.post(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/application-answer/approve",
    response_model=ApplicationMaterialRead,
    tags=["applications"],
)
def approve_application_answer(
    candidate_id: UUID,
    application_id: UUID,
    payload: ApplicationAnswerApprovalRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationMaterialRead:
    """Persist an answer after explicit approval and current-profile evidence validation."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    if (
        payload.draft.candidate_id != candidate_id
        or payload.draft.job_id != application.job_posting_id
    ):
        raise HTTPException(
            status_code=422,
            detail="The draft does not belong to this candidate and application job.",
        )
    try:
        _validate_evidence(candidate, payload.draft.source_evidence)
    except ApplicationPreparationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    material = ApplicationMaterial(
        application_id=application_id,
        material_type="application_answer",
        content=payload.draft.model_dump(mode="json"),
    )
    session.add(material)
    session.commit()
    session.refresh(material)
    return ApplicationMaterialRead(
        id=str(material.id), material_type="application_answer",
        content=material.content, approved_at=material.approved_at.isoformat(),
    )


@app.post(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/recruiter-message/approve",
    response_model=ApplicationMaterialRead,
    tags=["applications"],
)
def approve_recruiter_message(
    candidate_id: UUID,
    application_id: UUID,
    payload: RecruiterMessageApprovalRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationMaterialRead:
    """Persist outreach copy after explicit approval; never send it."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    if (
        payload.draft.candidate_id != candidate_id
        or payload.draft.job_id != application.job_posting_id
    ):
        raise HTTPException(
            status_code=422,
            detail="The draft does not belong to this candidate and application job.",
        )
    try:
        _validate_evidence(candidate, payload.draft.source_evidence)
    except ApplicationPreparationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    material = ApplicationMaterial(
        application_id=application_id,
        material_type="recruiter_message",
        content=payload.draft.model_dump(mode="json"),
    )
    session.add(material)
    session.commit()
    session.refresh(material)
    return ApplicationMaterialRead(
        id=str(material.id), material_type="recruiter_message",
        content=material.content, approved_at=material.approved_at.isoformat(),
    )


@app.get(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/materials",
    response_model=list[ApplicationMaterialRead],
    tags=["applications"],
)
def list_approved_application_materials(
    candidate_id: UUID,
    application_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> list[ApplicationMaterialRead]:
    """List approved answers and outreach drafts for review or copying."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")
    materials = session.scalars(
        select(ApplicationMaterial)
        .where(ApplicationMaterial.application_id == application_id)
        .order_by(ApplicationMaterial.created_at.desc())
    ).all()
    return [
        ApplicationMaterialRead(
            id=str(item.id), material_type=item.material_type,
            content=item.content, approved_at=item.approved_at.isoformat(),
        )
        for item in materials
    ]


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/application-packet",
    response_model=ApplicationPacketRead,
    tags=["applications"],
)
async def generate_application_packet(
    candidate_id: UUID,
    job_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationPacketRead:
    """Run the LangGraph fit-and-draft workflow without saving or submitting."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    model_service, _, _ = get_model_runtime()
    try:
        return await prepare_application_packet(session, candidate, job, model_service)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Application packet workflow is unavailable.",
        ) from exc


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/cover-letter",
    response_model=CoverLetterDraft,
    tags=["applications"],
)
async def draft_candidate_cover_letter(
    candidate_id: UUID,
    job_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> CoverLetterDraft:
    """Generate a job-specific cover letter draft without saving or submitting it."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    model_service, _, _ = get_model_runtime()
    try:
        return await generate_cover_letter(model_service, candidate, job)
    except CoverLetterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Cover letter generation provider is unavailable.",
        ) from exc


@app.post(
    "/api/v1/candidates/{candidate_id}/jobs/{job_id}/resume-pdf",
    tags=["resumes"],
)
def export_tailored_resume_pdf(
    candidate_id: UUID,
    job_id: UUID,
    draft: ResumeTailoringDraft,
    session: Annotated[Session, Depends(get_db)],
) -> FileResponse:
    """Export a reviewed tailoring draft as a physically verified one-page A4 PDF."""
    if draft.candidate_id != candidate_id or draft.job_id != job_id:
        raise HTTPException(
            status_code=422,
            detail="Draft does not match the requested candidate and job.",
        )
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    if session.get(JobPosting, job_id) is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    try:
        # The client may have edited the draft after generation. Revalidate it
        # against the current approved profile before rendering any document.
        validate_resume_draft(candidate, draft)
        pdf_bytes = render_resume_pdf(candidate, draft)
    except (ResumeTailoringError, ResumePdfRenderError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    filename = f"{candidate.full_name.strip().replace(' ', '_')}_Resume.pdf"
    return FileResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post(
    "/api/v1/candidates/{candidate_id}/resume/apply",
    response_model=CandidateProfileRead,
    tags=["resumes"],
)
def apply_resume_review(
    candidate_id: UUID,
    payload: ResumeReviewApplyRequest,
    session: Annotated[Session, Depends(get_db)],
) -> CandidateProfileRead:
    """Apply only explicitly reviewed resume fields to the candidate profile."""
    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    approved = payload.model_dump(exclude_unset=True)
    if "profile_summary" in approved:
        candidate.profile_summary = approved["profile_summary"]

    # Replace only sections explicitly submitted by the reviewer.
    for section in ("experience", "education", "projects"):
        if section in approved:
            setattr(candidate, section, approved[section] or [])

    if "skills" in approved:
        existing = {
            entry.skill.name.casefold(): CandidateSkillInput(
                name=entry.skill.name,
                proficiency_level=entry.proficiency_level,
                years_experience=entry.years_experience,
            )
            for entry in candidate.skills
        }
        for item in payload.skills or []:
            key = item.name.casefold()
            previous = existing.get(key)
            existing[key] = CandidateSkillInput(
                name=item.name,
                proficiency_level=item.proficiency_level
                if item.proficiency_level is not None
                else (previous.proficiency_level if previous else None),
                years_experience=(
                    item.years_experience
                    if item.years_experience is not None
                    else (previous.years_experience if previous else None)
                ),
            )

        try:
            replace_candidate_skills(session, candidate, list(existing.values()))
        except ValueError as exc:
            session.rollback()
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="Unable to apply the reviewed resume fields."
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


def _application_response(application: Application) -> ApplicationRead:
    """Build an application response with its associated job details."""
    return ApplicationRead(
        id=application.id,
        candidate_id=application.candidate_profile_id,
        status=application.status,
        application_url=application.application_url,
        notes=application.notes,
        tailored_resume_text=application.tailored_resume_text,
        cover_letter_text=application.cover_letter_text,
        applied_at=application.applied_at,
        created_at=application.created_at,
        updated_at=application.updated_at,
        job=_job_response(application.job),
    )


@app.post(
    "/api/v1/applications",
    response_model=ApplicationRead,
    tags=["applications"],
)
def save_application(
    payload: ApplicationCreate,
    response: Response,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRead:
    """Save a job to a candidate's tracker; repeated saves are idempotent."""
    if session.get(CandidateProfile, payload.candidate_id) is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    job = session.get(JobPosting, payload.job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")

    application, created = ApplicationRepository.create_if_missing(
        session,
        candidate_id=payload.candidate_id,
        job_id=payload.job_id,
        status=payload.status,
    )
    if created:
        job_destination = job.application_url or (job.raw_payload or {}).get(
            "external_application_url"
        )
        application.application_url = (
            str(payload.application_url)
            if payload.application_url
            else job_destination or job.canonical_url
        )
        application.notes = payload.notes
        application.applied_at = payload.applied_at
        session.flush()
        session.add(
            ApplicationStatusEvent(
                application_id=application.id,
                from_status=None,
                to_status=application.status,
                note="Application added to tracker.",
                changed_at=datetime.now(UTC),
            )
        )
        session.commit()
        response.status_code = status.HTTP_201_CREATED
    else:
        session.rollback()
        response.status_code = status.HTTP_200_OK

    saved = ApplicationRepository.get_by_id(session, application.id)
    return _application_response(saved)


@app.get(
    "/api/v1/candidates/{candidate_id}/applications",
    response_model=list[ApplicationRead],
    tags=["applications"],
)
def list_candidate_applications(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
    application_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(saved|applied|interview|offer|rejected|withdrawn)$",
    ),
) -> list[ApplicationRead]:
    """List a candidate's tracked applications, optionally filtered by status."""
    if session.get(CandidateProfile, candidate_id) is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    applications = ApplicationRepository.list_for_candidate(
        session, candidate_id, status=application_status
    )
    return [_application_response(item) for item in applications]


@app.get(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/history",
    response_model=list[ApplicationStatusEventRead],
    tags=["applications"],
)
def get_application_status_history(
    candidate_id: UUID,
    application_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> list[ApplicationStatusEventRead]:
    """Return the append-only status timeline for one candidate-owned application."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")
    events = session.scalars(
        select(ApplicationStatusEvent)
        .where(ApplicationStatusEvent.application_id == application_id)
        .order_by(
            ApplicationStatusEvent.from_status.is_not(None),
            ApplicationStatusEvent.changed_at,
            ApplicationStatusEvent.id,
        )
    ).all()
    return [ApplicationStatusEventRead.model_validate(event) for event in events]


@app.patch(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}",
    response_model=ApplicationRead,
    tags=["applications"],
)
def update_candidate_application(
    candidate_id: UUID,
    application_id: UUID,
    payload: ApplicationUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRead:
    """Update a tracked application's status, URL, notes or application date."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")

    previous_status = application.status
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is None:
            continue
        if field == "application_url":
            value = str(value)
        setattr(application, field, value)

    if application.status != previous_status:
        session.add(
            ApplicationStatusEvent(
                application_id=application.id,
                from_status=previous_status,
                to_status=application.status,
                note=changes.get("notes"),
                changed_at=datetime.now(UTC),
            )
        )
    session.commit()
    updated = ApplicationRepository.get_by_id(session, application_id)
    return _application_response(updated)


@app.post(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/resume/approve",
    response_model=ApplicationRead,
    tags=["applications"],
)
def approve_application_resume(
    candidate_id: UUID,
    application_id: UUID,
    payload: ResumeApprovalRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRead:
    """Save a tailored resume only after explicit approval and evidence revalidation."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")

    draft = payload.draft
    if draft.candidate_id != candidate_id or draft.job_id != application.job_posting_id:
        raise HTTPException(
            status_code=422,
            detail="The resume draft does not belong to this candidate and application job.",
        )
    if not draft.requires_human_approval:
        raise HTTPException(
            status_code=422,
            detail="The draft must retain its human-approval requirement.",
        )

    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    try:
        validate_resume_draft(candidate, draft)
        # Approval must never save a resume that cannot be exported in the
        # promised one-page A4 format at readable font sizes.
        render_resume_pdf(candidate, draft)
    except (ResumeTailoringError, ResumePdfRenderError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sections = [
        candidate.full_name,
        candidate.email or "",
        draft.headline or candidate.headline or "",
        "PROFESSIONAL SUMMARY",
        draft.summary,
        "TECHNICAL SKILLS",
        ", ".join(draft.skills_to_highlight),
    ]
    if draft.experience_bullets:
        sections.extend(
            ["EXPERIENCE", *[f"- {item.text}" for item in draft.experience_bullets]]
        )
    if draft.project_bullets:
        sections.extend(
            ["PROJECTS", *[f"- {item.text}" for item in draft.project_bullets]]
        )
    education = []
    for item in candidate.education or []:
        parts = [
            item.get(key)
            for key in ("qualification", "field_of_study", "institution", "graduation_date")
            if item.get(key)
        ]
        if parts:
            education.append(" | ".join(parts))
    if education:
        sections.extend(["EDUCATION", *education])

    application.tailored_resume_text = "\n".join(
        section for section in sections if section
    )
    session.commit()
    saved = ApplicationRepository.get_by_id(session, application_id)
    return _application_response(saved)


@app.post(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/packet/approve",
    response_model=ApplicationRead,
    tags=["applications"],
)
def approve_application_packet(
    candidate_id: UUID,
    application_id: UUID,
    payload: ApplicationPacketApprovalRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRead:
    """Atomically save both packet documents after explicit human approval."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")

    resume_draft = payload.resume_draft
    cover_letter_draft = payload.cover_letter_draft
    if (
        resume_draft.candidate_id != candidate_id
        or cover_letter_draft.candidate_id != candidate_id
        or resume_draft.job_id != application.job_posting_id
        or cover_letter_draft.job_id != application.job_posting_id
    ):
        raise HTTPException(
            status_code=422,
            detail="Both drafts must belong to this candidate and application job.",
        )
    if not resume_draft.requires_human_approval or not cover_letter_draft.requires_human_approval:
        raise HTTPException(
            status_code=422,
            detail="Both drafts must retain their human-approval requirement.",
        )

    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    try:
        validate_resume_draft(candidate, resume_draft)
        # Keep the two-document approval atomic: neither document is saved
        # unless the resume also passes the physical A4 page-count check.
        render_resume_pdf(candidate, resume_draft)
        cover_letter_text = render_cover_letter_text(candidate, cover_letter_draft)
    except (ResumeTailoringError, ResumePdfRenderError, CoverLetterError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    sections = [
        candidate.full_name,
        candidate.email or "",
        resume_draft.headline or candidate.headline or "",
        "PROFESSIONAL SUMMARY",
        resume_draft.summary,
        "TECHNICAL SKILLS",
        ", ".join(resume_draft.skills_to_highlight),
    ]
    if resume_draft.experience_bullets:
        sections.extend(
            ["EXPERIENCE", *[f"- {item.text}" for item in resume_draft.experience_bullets]]
        )
    if resume_draft.project_bullets:
        sections.extend(
            ["PROJECTS", *[f"- {item.text}" for item in resume_draft.project_bullets]]
        )
    education = []
    for item in candidate.education or []:
        parts = [
            item.get(key)
            for key in ("qualification", "field_of_study", "institution", "graduation_date")
            if item.get(key)
        ]
        if parts:
            education.append(" | ".join(parts))
    if education:
        sections.extend(["EDUCATION", *education])

    application.tailored_resume_text = "\n".join(
        section for section in sections if section
    )
    application.cover_letter_text = cover_letter_text
    session.commit()
    saved = ApplicationRepository.get_by_id(session, application_id)
    return _application_response(saved)


@app.post(
    "/api/v1/candidates/{candidate_id}/applications/{application_id}/cover-letter/approve",
    response_model=ApplicationRead,
    tags=["applications"],
)
def approve_application_cover_letter(
    candidate_id: UUID,
    application_id: UUID,
    payload: CoverLetterApprovalRequest,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationRead:
    """Save a cover letter only after explicit approval and evidence revalidation."""
    application = ApplicationRepository.get_by_id(session, application_id)
    if application is None or application.candidate_profile_id != candidate_id:
        raise HTTPException(status_code=404, detail="Application not found.")

    draft = payload.draft
    if draft.candidate_id != candidate_id or draft.job_id != application.job_posting_id:
        raise HTTPException(
            status_code=422,
            detail="The cover letter draft does not belong to this candidate and application job.",
        )
    if not draft.requires_human_approval:
        raise HTTPException(
            status_code=422,
            detail="The draft must retain its human-approval requirement.",
        )

    candidate = get_candidate_with_skills(session, candidate_id)
    if candidate is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    try:
        application.cover_letter_text = render_cover_letter_text(candidate, draft)
    except CoverLetterError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    session.commit()
    saved = ApplicationRepository.get_by_id(session, application_id)
    return _application_response(saved)


@app.get(
    "/api/v1/candidates/{candidate_id}/matches",
    response_model=JobMatchListRead,
    tags=["matching"],
)
def match_candidate_jobs(
    candidate_id: UUID,
    session: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=100, ge=1, le=100),
) -> JobMatchListRead:
    """Rank jobs and expose the deterministic eligibility exclusions."""
    report = get_candidate_job_matches(session, candidate_id, limit=limit)
    if report is None:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    return JobMatchListRead(
        candidate_id=str(candidate_id),
        scoring_method=(
            "role relevance 40%, requirements-based skill overlap 40%, "
            "location/work-mode fit 20%; scores below 20 are omitted from matches. "
            "Clearly senior titles and minimum experience above 2 years are excluded."
        ),
        matches=[
            JobMatchRead(
                job=_job_response(match.job),
                match_score=match.score,
                matched_roles=match.matched_roles,
                matched_skills=match.matched_skills,
                reasons=match.reasons,
                match_explanation=(
                    f"{match.score}/100: " + "; ".join(match.reasons)
                ),
            )
            for match in report.matches
        ],
        excluded_jobs=[
            JobExclusionRead(
                job_id=str(item.job.id),
                company_name=item.job.company.name if item.job.company else None,
                title=item.job.title,
                canonical_url=item.job.canonical_url,
                exclusion_reasons=item.reasons,
            )
            for item in report.excluded_jobs
        ],
    )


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


def _sync_jobs(session: Session, jobs: list[JobIngestRequest]) -> JobSyncResult:
    """Persist a fetched batch atomically through the canonical ingestion service."""
    created = 0
    updated = 0
    try:
        for payload in jobs:
            _, was_created = ingest_job_record(session, payload)
            if was_created:
                created += 1
            else:
                updated += 1
        session.commit()
    except (IntegrityError, ValueError):
        session.rollback()
        raise
    return JobSyncResult(fetched=len(jobs), created=created, updated=updated)


@app.post("/api/v1/jobs/sync/greenhouse", response_model=JobSyncResult, tags=["jobs"])
def sync_greenhouse_jobs(
    payload: GreenhouseSyncRequest,
    session: Annotated[Session, Depends(get_db)],
) -> JobSyncResult:
    """Fetch a public Greenhouse board and persist its normalized job postings."""
    try:
        jobs = fetch_greenhouse_jobs(
            company_name=payload.company_name,
            board_token=payload.board_token,
            country=payload.country,
            company_website_url=payload.company_website_url,
            careers_url=payload.careers_url,
        )
        return _sync_jobs(session, jobs)
    except httpx.HTTPError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Greenhouse job board could not be reached.",
        ) from exc
    except (IntegrityError, ValueError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Greenhouse jobs could not be normalized or saved.",
        ) from exc


@app.post("/api/v1/jobs/sync/lever", response_model=JobSyncResult, tags=["jobs"])
def sync_lever_jobs(
    payload: LeverSyncRequest,
    session: Annotated[Session, Depends(get_db)],
) -> JobSyncResult:
    """Fetch a public Lever site and persist its normalized job postings."""
    try:
        jobs = fetch_lever_jobs(
            company_name=payload.company_name,
            site=payload.site,
            country=payload.country,
            company_website_url=payload.company_website_url,
            careers_url=payload.careers_url,
        )
        return _sync_jobs(session, jobs)
    except httpx.HTTPError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Lever job board could not be reached.",
        ) from exc
    except (IntegrityError, ValueError) as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Lever jobs could not be normalized or saved.",
        ) from exc


@app.get(
    "/api/v1/jobs",
    response_model=list[JobPostingRead],
    tags=["jobs"],
)
def list_jobs(
    session: Annotated[Session, Depends(get_db)],
    country: str | None = Query(default=None, min_length=2, max_length=120),
    work_mode: str | None = Query(default=None, pattern="^(onsite|hybrid|remote)$"),
    role: str | None = Query(default=None, min_length=2, max_length=120),
    keyword: str | None = Query(default=None, min_length=2, max_length=120),
    max_experience_years: float | None = Query(default=None, ge=0, le=60),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list[JobPostingRead]:
    """List active jobs with optional location and work-mode filters."""
    jobs = JobPostingRepository.list_active(
        session,
        country=country,
        work_mode=work_mode,
        role=role,
        keyword=keyword,
        max_experience_years=max_experience_years,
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
