"""Human-managed employer/ATS application destination API."""
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from careerdemon.database.models import Application, JobPosting
from careerdemon.database.session import get_db
from careerdemon.schemas.jobs import (
    ApplicationDestinationUpdate,
    ApplicationDestinationUpdateResult,
)
from careerdemon.services.application_destination import (
    classify_application_destination,
    normalize_application_url,
)

router = APIRouter(prefix="/api/v1/jobs", tags=["application destinations"])


@router.post(
    "/{job_id}/application-destination",
    response_model=ApplicationDestinationUpdateResult,
)
def update_application_destination(
    job_id: UUID,
    payload: ApplicationDestinationUpdate,
    session: Annotated[Session, Depends(get_db)],
) -> ApplicationDestinationUpdateResult:
    """Save a shared job destination without overwriting per-application overrides."""
    job = session.get(JobPosting, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job posting not found.")
    try:
        destination = normalize_application_url(payload.application_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    raw_payload = dict(job.raw_payload or {})
    previous_destination = job.application_url or raw_payload.get("external_application_url")
    job.application_url = destination
    if destination:
        raw_payload["external_application_url"] = destination
    else:
        raw_payload.pop("external_application_url", None)
    job.raw_payload = raw_payload

    applications = session.scalars(
        select(Application).where(Application.job_posting_id == job.id)
    ).all()
    updated = 0
    for application in applications:
        current = application.application_url
        if current is None or current == job.canonical_url or (
            previous_destination is not None and current == previous_destination
        ):
            application.application_url = destination or job.canonical_url
            updated += 1

    session.commit()
    classification = classify_application_destination(destination)
    return ApplicationDestinationUpdateResult(
        job_id=job.id,
        application_url=destination,
        application_provider=classification["application_provider"],
        application_destination_type=classification["application_destination_type"],
        applications_updated=updated,
        note=(
            "Domain recognition is informational only. This URL was not fetched or "
            "independently verified; open it and review the destination before applying."
        ),
    )
