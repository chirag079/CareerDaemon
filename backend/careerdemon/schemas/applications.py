"""Request and response schemas for application tracking."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl

from careerdemon.schemas.cover_letter import CoverLetterDraft
from careerdemon.schemas.jobs import JobPostingRead
from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft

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


class ResumeApprovalRequest(BaseModel):
    """Require an explicit human confirmation before saving a tailored resume."""

    approved: Literal[True]
    draft: ResumeTailoringDraft


class CoverLetterApprovalRequest(BaseModel):
    """Require explicit human confirmation before saving a cover letter."""

    approved: Literal[True]
    draft: CoverLetterDraft


class ApplicationPacketApprovalRequest(BaseModel):
    """Require one explicit approval before saving both packet documents."""

    approved: Literal[True]
    resume_draft: ResumeTailoringDraft
    cover_letter_draft: CoverLetterDraft


class ApplicationRead(BaseModel):
    """Application tracker item with its associated job and approved resume."""

    id: UUID
    candidate_id: UUID
    status: ApplicationStatus
    application_url: str | None
    notes: str | None
    tailored_resume_text: str | None
    cover_letter_text: str | None
    applied_at: datetime | None
    created_at: datetime
    updated_at: datetime
    job: JobPostingRead
