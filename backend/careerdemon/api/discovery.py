"""Multi-source public ATS discovery and link verification endpoints."""
from collections.abc import Callable
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon.database.models import JobPosting
from careerdemon.database.session import get_db
from careerdemon.schemas.discovery import (
    JobDiscoverySyncRequest,
    JobDiscoverySyncResult,
    JobVerificationBatchRequest,
    JobVerificationBatchResult,
    JobVerificationResult,
    SourceSyncOutcome,
)
from careerdemon.services.ashby import fetch_ashby_jobs
from careerdemon.services.ats import fetch_greenhouse_jobs, fetch_lever_jobs
from careerdemon.services.ats_extended import (
    fetch_arbeitnow_jobs,
    fetch_breezy_jobs,
    fetch_personio_jobs,
    fetch_recruitee_jobs,
    fetch_remoteok_jobs,
    fetch_remotive_jobs,
    fetch_smartrecruiters_jobs,
    fetch_teamtailor_jobs,
    fetch_workable_jobs,
)
from careerdemon.services.jobs import ingest_job
from careerdemon.services.verification import verify_job_url

router = APIRouter(prefix="/api/v1/jobs", tags=["job discovery"])

FETCHERS: dict[str, Callable] = {
    "greenhouse": fetch_greenhouse_jobs,
    "lever": fetch_lever_jobs,
    "ashby": fetch_ashby_jobs,
    "smartrecruiters": fetch_smartrecruiters_jobs,
    "workable": fetch_workable_jobs,
    "recruitee": fetch_recruitee_jobs,
    "personio": fetch_personio_jobs,
    "teamtailor": fetch_teamtailor_jobs,
    "breezy": fetch_breezy_jobs,
    "remotive": fetch_remotive_jobs,
    "arbeitnow": fetch_arbeitnow_jobs,
    "remoteok": fetch_remoteok_jobs,
}


@router.post("/discover/sync", response_model=JobDiscoverySyncResult)
def sync_discovery_sources(
    payload: JobDiscoverySyncRequest,
    session: Annotated[Session, Depends(get_db)],
) -> JobDiscoverySyncResult:
    """Sync configured public ATS boards; one failed board does not discard others."""
    outcomes: list[SourceSyncOutcome] = []
    total_fetched = total_created = total_updated = 0
    for source in payload.sources:
        fetcher = FETCHERS[source.provider]
        try:
            kwargs = {
                "company_name": source.company_name,
                "country": source.country,
                "company_website_url": (
                    str(source.company_website_url) if source.company_website_url else None
                ),
                "careers_url": str(source.careers_url) if source.careers_url else None,
            }
            identifier = (
                "board_token" if source.provider == "greenhouse"
                else "site" if source.provider == "lever" else "board_id"
            )
            kwargs[identifier] = source.board_id
            jobs = fetcher(**kwargs)
            created = updated = 0
            for job in jobs:
                _, was_created = ingest_job(session, job)
                created += int(was_created)
                updated += int(not was_created)
            session.commit()
            outcome = SourceSyncOutcome(
                provider=source.provider, company_name=source.company_name,
                fetched=len(jobs), created=created, updated=updated,
            )
        except (httpx.HTTPError, ValueError, IntegrityError) as exc:
            session.rollback()
            outcome = SourceSyncOutcome(
                provider=source.provider, company_name=source.company_name,
                error=f"{type(exc).__name__}: source could not be synced.",
            )
        outcomes.append(outcome)
        total_fetched += outcome.fetched
        total_created += outcome.created
        total_updated += outcome.updated

    failed = sum(item.error is not None for item in outcomes)
    return JobDiscoverySyncResult(
        sources=outcomes, fetched=total_fetched, created=total_created,
        updated=total_updated, failed_sources=failed,
    )


@router.post("/verify", response_model=JobVerificationBatchResult)
def verify_discovered_jobs(
    payload: JobVerificationBatchRequest,
    session: Annotated[Session, Depends(get_db)],
) -> JobVerificationBatchResult:
    """Verify saved job links in bounded batches; never deactivate inconclusive links."""
    results: list[JobVerificationResult] = []
    for job_id in payload.job_ids:
        job = session.get(JobPosting, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Job {job_id} was not found.")
        outcome = verify_job_url(job)
        for field, value in outcome.items():
            setattr(job, field, value)
        if outcome["verification_status"] == "expired":
            job.status = "expired"
        elif outcome["verification_status"] == "verified" and job.status == "expired":
            job.status = "active"
        results.append(JobVerificationResult(
            job_id=job.id, url=job.canonical_url,
            verification_status=outcome["verification_status"],
            http_status=outcome["verification_http_status"],
            note=outcome["verification_note"],
            checked_at=outcome["verification_checked_at"].isoformat(),
        ))
    session.commit()
    return JobVerificationBatchResult(
        checked=len(results),
        verified=sum(item.verification_status == "verified" for item in results),
        expired=sum(item.verification_status == "expired" for item in results),
        unknown=sum(item.verification_status == "unknown" for item in results),
        results=results,
    )
