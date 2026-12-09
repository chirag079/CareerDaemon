"""Contracts for evidence-grounded, job-specific cover letters."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CoverLetterParagraph(BaseModel):
    """A paragraph with evidence for candidate-specific factual claims."""

    text: str = Field(min_length=1, max_length=1600)
    source_evidence: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("text")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Paragraph cannot be blank.")
        return value


class CoverLetterDraft(BaseModel):
    """A reviewable cover letter draft; never an application submission."""

    candidate_id: UUID
    job_id: UUID
    job_title: str
    company_name: str
    subject: str = Field(min_length=1, max_length=180)
    greeting: str = Field(min_length=1, max_length=160)
    paragraphs: list[CoverLetterParagraph] = Field(min_length=2, max_length=5)
    closing: str = Field(min_length=1, max_length=300)
    provider: str
    model: str
    requires_human_approval: bool = True
