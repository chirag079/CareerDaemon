"""Business logic for normalizing and persisting discovered job postings."""

from datetime import UTC, datetime
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerdemon.database.models import Company, JobPosting, JobSource
from careerdemon.schemas.jobs import JobIngestRequest
from careerdemon.services.application_destination import normalize_application_url


def normalize_company_name(value: str) -> str:
    """Return a stable company key without changing the display name."""
    return " ".join(value.casefold().split())


def normalize_job_url(value: str) -> str:
    """Normalize URL casing and fragments while preserving meaningful query parameters."""
    parsed = urlsplit(value.strip())
    scheme = parsed.scheme.lower()
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise ValueError("Job URL must include a hostname")
    port = f":{parsed.port}" if parsed.port else ""
    netloc = f"{hostname}{port}"
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit((scheme, netloc, path, parsed.query, ""))


def _get_or_create_company(session: Session, name: str, website_url: str | None,
                           careers_url: str | None) -> Company:
    normalized_name = normalize_company_name(name)
    company = session.scalar(
        select(Company).where(Company.normalized_name == normalized_name)
    )
    if company is None:
        company = Company(
            name=name,
            normalized_name=normalized_name,
            website_url=website_url,
            careers_url=careers_url,
        )
        session.add(company)
        session.flush()
    else:
        if company.website_url is None and website_url:
            company.website_url = website_url
        if company.careers_url is None and careers_url:
            company.careers_url = careers_url
    return company


def _get_or_create_source(session: Session, source_data) -> JobSource:
    source = session.scalar(select(JobSource).where(JobSource.name == source_data.name))
    if source is None:
        source = JobSource(**source_data.model_dump())
        session.add(source)
        session.flush()
    elif source.source_type != source_data.source_type:
        raise ValueError("An existing source name cannot be reused with a different source type")
    return source


def ingest_job(session: Session, payload: JobIngestRequest) -> tuple[JobPosting, bool]:
    """Insert a new job or refresh an existing job identified by URL/source ID."""
    company = _get_or_create_company(
        session,
        payload.company.name,
        payload.company.website_url,
        payload.company.careers_url,
    )
    source = _get_or_create_source(session, payload.source)
    job_data = payload.job.model_dump()
    raw_payload = dict(job_data.get("raw_payload") or {})
    destination_input = job_data.get("application_url") or raw_payload.get(
        "external_application_url"
    )
    destination = normalize_application_url(destination_input)
    if destination:
        raw_payload["external_application_url"] = destination
    else:
        raw_payload.pop("external_application_url", None)
    job_data["application_url"] = destination
    job_data["raw_payload"] = raw_payload
    job_data["canonical_url"] = normalize_job_url(job_data["canonical_url"])

    job = session.scalar(
        select(JobPosting).where(JobPosting.canonical_url == job_data["canonical_url"])
    )
    if job is None and job_data["external_id"] is not None:
        job = session.scalar(
            select(JobPosting).where(
                JobPosting.source_id == source.id,
                JobPosting.external_id == job_data["external_id"],
            )
        )

    created = job is None
    if not created and not job_data["application_url"]:
        # Preserve typed and Phase 20 JSON-only destinations during feed refreshes.
        existing_raw_payload = dict(job.raw_payload or {})
        existing_destination = job.application_url or existing_raw_payload.get(
            "external_application_url"
        )
        try:
            existing_destination = normalize_application_url(existing_destination)
        except ValueError:
            existing_destination = None
        if existing_destination:
            job_data["application_url"] = existing_destination
            raw_payload = dict(job_data.get("raw_payload") or {})
            raw_payload["external_application_url"] = existing_destination
            job_data["raw_payload"] = raw_payload
    if created:
        job = JobPosting(
            **job_data,
            company_id=company.id,
            source_id=source.id,
            status="active",
        )
        session.add(job)
    else:
        for field, value in job_data.items():
            setattr(job, field, value)
        job.company_id = company.id
        job.status = "active"
    job.last_verified_at = datetime.now(UTC)
    session.flush()
    return job, created
