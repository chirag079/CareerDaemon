"""Saved ATS source registry and source-grounded recruiter intelligence APIs."""
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon.database.models import (
    Company,
    DiscoverySource,
    JobPosting,
    RecruiterContact,
)
from careerdemon.database.session import get_db
from careerdemon.schemas.discovery import JobDiscoverySyncResult, SourceSyncOutcome
from careerdemon.schemas.recruiter_intelligence import (
    DiscoverySourceCreate,
    DiscoverySourceRead,
    DiscoverySourceUpdate,
    RecruiterContactRead,
    RecruiterExtractionResult,
)
from careerdemon.services.ashby import fetch_ashby_jobs
from careerdemon.services.ats import fetch_greenhouse_jobs, fetch_lever_jobs
from careerdemon.services.jobs import ingest_job
from careerdemon.services.recruiter_intelligence import extract_published_recruiter_contacts

router = APIRouter(prefix="/api/v1", tags=["source registry and recruiter intelligence"])
FETCHERS = {
    "greenhouse": (fetch_greenhouse_jobs, "board_token"),
    "lever": (fetch_lever_jobs, "site"),
    "ashby": (fetch_ashby_jobs, "board_id"),
}


def _source_read(source: DiscoverySource) -> DiscoverySourceRead:
    return DiscoverySourceRead(
        id=source.id,
        provider=source.provider,
        company_name=source.company_name,
        board_id=source.board_id,
        country=source.country,
        company_website_url=source.company_website_url,
        careers_url=source.careers_url,
        enabled=source.enabled,
        last_synced_at=source.last_synced_at,
        last_sync_error=source.last_sync_error,
        created_at=source.created_at,
        updated_at=source.updated_at,
    )


def _contact_read(contact: RecruiterContact, job: JobPosting) -> RecruiterContactRead:
    return RecruiterContactRead(
        id=contact.id,
        job_id=job.id,
        company_name=job.company.name if job.company else None,
        job_title=job.title,
        contact_name=contact.contact_name,
        email=contact.email,
        contact_type=contact.contact_type,
        confidence=contact.confidence,
        source_url=contact.source_url,
        evidence_excerpt=contact.evidence_excerpt,
        created_at=contact.created_at,
    )


@router.post(
    "/discovery-sources",
    response_model=DiscoverySourceRead,
    status_code=status.HTTP_201_CREATED,
)
def register_discovery_source(
    payload: DiscoverySourceCreate,
    session: Annotated[Session, Depends(get_db)],
) -> DiscoverySourceRead:
    """Save a public ATS board for repeatable local discovery runs."""
    source = DiscoverySource(
        provider=payload.provider,
        company_name=payload.company_name,
        board_id=payload.board_id,
        country=payload.country,
        company_website_url=(
            str(payload.company_website_url) if payload.company_website_url else None
        ),
        careers_url=str(payload.careers_url) if payload.careers_url else None,
        enabled=payload.enabled,
    )
    session.add(source)
    try:
        session.commit()
        session.refresh(source)
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=409, detail="This provider and board ID are already registered."
        ) from exc
    return _source_read(source)


@router.get("/discovery-sources", response_model=list[DiscoverySourceRead])
def list_discovery_sources(
    session: Annotated[Session, Depends(get_db)],
) -> list[DiscoverySourceRead]:
    sources = session.scalars(
        select(DiscoverySource).order_by(DiscoverySource.company_name)
    ).all()
    return [_source_read(source) for source in sources]


@router.patch("/discovery-sources/{source_id}", response_model=DiscoverySourceRead)
def update_discovery_source(
    source_id: UUID,
    payload: DiscoverySourceUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> DiscoverySourceRead:
    source = session.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Discovery source not found.")
    source.enabled = payload.enabled
    session.commit()
    session.refresh(source)
    return _source_read(source)


@router.delete("/discovery-sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_discovery_source(
    source_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> None:
    source = session.get(DiscoverySource, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="Discovery source not found.")
    session.delete(source)
    session.commit()


@router.post("/discovery-sources/sync", response_model=JobDiscoverySyncResult)
def sync_registered_sources(
    session: Annotated[Session, Depends(get_db)],
) -> JobDiscoverySyncResult:
    """Sync every enabled registered board, preserving per-board failures."""
    sources = session.scalars(
        select(DiscoverySource).where(DiscoverySource.enabled.is_(True))
    ).all()
    outcomes: list[SourceSyncOutcome] = []
    for source in sources:
        fetcher, identifier_name = FETCHERS[source.provider]
        try:
            kwargs = {
                "company_name": source.company_name,
                "country": source.country,
                "company_website_url": source.company_website_url,
                "careers_url": source.careers_url,
                identifier_name: source.board_id,
            }
            jobs = fetcher(**kwargs)
            created = updated = 0
            for job in jobs:
                _, was_created = ingest_job(session, job)
                created += int(was_created)
                updated += int(not was_created)
            source.last_synced_at = datetime.now(UTC)
            source.last_sync_error = None
            session.commit()
            outcomes.append(SourceSyncOutcome(
                provider=source.provider,
                company_name=source.company_name,
                fetched=len(jobs),
                created=created,
                updated=updated,
            ))
        except Exception as exc:  # Isolate independent public provider failures.
            session.rollback()
            failed_source = session.get(DiscoverySource, source.id)
            if failed_source is not None:
                failed_source.last_sync_error = type(exc).__name__
                session.commit()
            outcomes.append(SourceSyncOutcome(
                provider=source.provider,
                company_name=source.company_name,
                error=f"{type(exc).__name__}: source could not be synced.",
            ))
    return JobDiscoverySyncResult(
        sources=outcomes,
        fetched=sum(item.fetched for item in outcomes),
        created=sum(item.created for item in outcomes),
        updated=sum(item.updated for item in outcomes),
        failed_sources=sum(item.error is not None for item in outcomes),
    )


@router.post(
    "/jobs/{job_id}/recruiter-contacts/extract",
    response_model=RecruiterExtractionResult,
)
def extract_recruiter_contacts(
    job_id: UUID,
    session: Annotated[Session, Depends(get_db)],
) -> RecruiterExtractionResult:
    """Extract explicit contact details from a stored job description, never infer emails."""
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")
    if not job.description_text:
        return RecruiterExtractionResult(
            job_id=job.id,
            discovered=0,
            contacts=[],
            note="This job has no description text to inspect.",
        )
    contacts = extract_published_recruiter_contacts(session, job)
    session.commit()
    return RecruiterExtractionResult(
        job_id=job.id,
        discovered=len(contacts),
        contacts=[_contact_read(contact, job) for contact in contacts],
        note="Only email addresses explicitly present in the job description were extracted.",
    )


@router.get("/recruiter-contacts", response_model=list[RecruiterContactRead])
def list_recruiter_contacts(
    session: Annotated[Session, Depends(get_db)],
    company: Annotated[str | None, Query(max_length=240)] = None,
) -> list[RecruiterContactRead]:
    statement = (
        select(RecruiterContact, JobPosting)
        .join(JobPosting, RecruiterContact.job_id == JobPosting.id)
        .order_by(RecruiterContact.created_at.desc())
    )
    if company:
        statement = statement.join(
            Company, JobPosting.company_id == Company.id
        ).where(Company.name.ilike(f"%{company}%"))
    rows = session.execute(statement.limit(500)).all()
    return [_contact_read(contact, job) for contact, job in rows]
