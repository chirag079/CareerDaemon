"""Application preparation and human approval endpoints.

This API records approval and confirmed submission state. It does not submit applications
or interact with third-party sites; browser assistance is implemented separately.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from careerdemon.db.models import ApplicationRecord, JobRecord, ResumeVersionRecord
from careerdemon.db.session import get_db_session

router = APIRouter(prefix="/api/v1/applications", tags=["applications"])


class PrepareApplicationRequest(BaseModel):
    resume_version_id: UUID | None = None
    answers: dict[str, Any] = Field(default_factory=dict)


class SubmissionConfirmation(BaseModel):
    confirmation_reference: str = Field(min_length=1, max_length=1000)


@router.post("/{job_id}/prepare")
async def prepare_application(
    job_id: UUID,
    payload: PrepareApplicationRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    job = await session.get(JobRecord, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.is_open is False:
        raise HTTPException(status_code=409, detail="Job is marked closed")

    existing = await session.scalar(
        select(ApplicationRecord).where(ApplicationRecord.job_id == job_id)
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="An application already exists for this job")

    if payload.resume_version_id is not None:
        resume_exists = await session.get(ResumeVersionRecord, payload.resume_version_id)
        if resume_exists is None:
            raise HTTPException(status_code=404, detail="Resume version not found")

    application = ApplicationRecord(
        job_id=job_id,
        resume_version_id=payload.resume_version_id,
        status="prepared",
        approval_required=True,
        application_answers=payload.answers,
    )
    session.add(application)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            status_code=409, detail="An application already exists for this job"
        ) from exc
    await session.refresh(application)
    return {
        "application_id": str(application.id),
        "job_id": str(application.job_id),
        "status": application.status,
        "approval_required": application.approval_required,
    }


@router.get("")
async def list_applications(
    limit: int = 100,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    result = await session.scalars(
        select(ApplicationRecord)
        .order_by(ApplicationRecord.created_at.desc())
        .limit(limit)
    )
    items = list(result.all())
    return {
        "count": len(items),
        "applications": [
            {
                "application_id": str(item.id),
                "job_id": str(item.job_id),
                "resume_version_id": (
                    str(item.resume_version_id) if item.resume_version_id else None
                ),
                "status": item.status,
                "approval_required": item.approval_required,
                "approved_at": item.approved_at.isoformat() if item.approved_at else None,
                "submitted_at": item.submitted_at.isoformat() if item.submitted_at else None,
            }
            for item in items
        ],
    }


@router.post("/{application_id}/approve")
async def approve_application(
    application_id: UUID,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    application = await session.get(ApplicationRecord, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if application.status != "prepared" or not application.approval_required:
        raise HTTPException(status_code=409, detail="Application is not awaiting approval")
    application.status = "approved"
    application.approval_required = False
    application.approved_at = datetime.now(UTC)
    await session.commit()
    return {"application_id": str(application.id), "status": application.status}


@router.post("/{application_id}/record-submission")
async def record_submission(
    application_id: UUID,
    payload: SubmissionConfirmation,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    application = await session.get(ApplicationRecord, application_id)
    if application is None:
        raise HTTPException(status_code=404, detail="Application not found")
    if application.status != "approved" or application.approved_at is None:
        raise HTTPException(status_code=409, detail="Application must be approved first")
    application.status = "submitted"
    application.submitted_at = datetime.now(UTC)
    application.confirmation_reference = payload.confirmation_reference
    await session.commit()
    return {"application_id": str(application.id), "status": application.status}
