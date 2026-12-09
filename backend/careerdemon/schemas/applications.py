"""Request and response schemas for application tracking."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from careerdemon.schemas.jobs import JobPostingRead

ApplicationStatus = Literal[
    "saved",
    "applied",
    "interview",
    "offer",
    "rejected",
    "withdrawn",
]


class ApplicationCreate(BaseModel):
    """Save a job to a candidate's application tracker."""

    candidate_id: UUID
    job_id: UUID
    status: ApplicationStatus = "saved"
    application_url: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=5000)
    applied_at: datetime | None = None


class ApplicationUpdate(BaseModel):
    """Update the status and supporting details of a tracked application."""

    status: ApplicationStatus | None = None
    application_url: HttpUrl | None = None
    notes: str | None = Field(default=None, max_length=5000)
    applied_at: datetime | None = None


class ApplicationRead(BaseModel):
    """Application tracker item with its associated job."""

    id: UUID
    candidate_id: UUID
    status: ApplicationStatus
    application_url: str | None
    notes: str | None
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
    job: JobPostingRead
