"""Schemas for evidence-grounded application answers and recruiter outreach."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ApplicationAnswerRequest(BaseModel):
    """A single application question and optional candidate-provided context."""

    question: str = Field(min_length=5, max_length=2000)
    additional_context: str | None = Field(default=None, max_length=2000)

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Question cannot be blank.")
        return value


class ApplicationAnswerDraft(BaseModel):
    """Reviewable answer; it is never submitted automatically."""

    candidate_id: UUID
    job_id: UUID
    question: str
    answer: str = Field(min_length=1, max_length=4000)
    source_evidence: list[str] = Field(min_length=1, max_length=10)
    missing_evidence: list[str] = Field(default_factory=list, max_length=10)
    provider: str
    model: str
    requires_human_approval: Literal[True] = True


class RecruiterMessageRequest(BaseModel):
    """Inputs for a recruiter outreach draft."""

    channel: Literal["email", "linkedin"] = "linkedin"
    recipient_context: str | None = Field(default=None, max_length=1000)
    purpose: str = Field(default="express interest in the role", min_length=3, max_length=300)


class RecruiterMessageDraft(BaseModel):
    """Reviewable outreach copy with evidence for candidate-specific claims."""

    candidate_id: UUID
    job_id: UUID
    channel: Literal["email", "linkedin"]
    subject: str | None = Field(default=None, max_length=180)
    message: str = Field(min_length=1, max_length=3000)
    source_evidence: list[str] = Field(min_length=1, max_length=10)
    provider: str
    model: str
    requires_human_approval: Literal[True] = True


class ApplicationAnswerApprovalRequest(BaseModel):
    """Explicit approval for a generated application answer."""

    approved: Literal[True]
    draft: ApplicationAnswerDraft


class RecruiterMessageApprovalRequest(BaseModel):
    """Explicit approval for generated recruiter outreach."""

    approved: Literal[True]
    draft: RecruiterMessageDraft


class ApplicationMaterialRead(BaseModel):
    """Persisted human-approved application material."""

    id: str
    material_type: Literal["application_answer", "recruiter_message"]
    content: dict
    approved_at: str
