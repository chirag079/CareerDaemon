"""Contracts for LangGraph-prepared application packets."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from careerdemon.schemas.cover_letter import CoverLetterDraft
from careerdemon.schemas.resume_tailoring import ResumeTailoringDraft


class ApplicationPacketRead(BaseModel):
    """Generated application materials and match assessment; nothing is saved."""

    candidate_id: UUID
    job_id: UUID
    job_title: str
    status: Literal["ready", "not_matched", "incomplete"]
    match_score: int | None = Field(default=None, ge=0, le=100)
    match_reasons: list[str] = Field(default_factory=list)
    resume_draft: ResumeTailoringDraft | None = None
    cover_letter_draft: CoverLetterDraft | None = None
    errors: list[str] = Field(default_factory=list)
    requires_human_approval: Literal[True] = True
