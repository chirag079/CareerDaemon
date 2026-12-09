"""Contracts for job-specific, evidence-grounded resume tailoring."""

from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class TailoredResumeBullet(BaseModel):
    section: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=500)
    source_evidence: str = Field(min_length=1, max_length=1000)

    @field_validator("text", "source_evidence")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("Text cannot be blank.")
        return value


class ResumeTailoringDraft(BaseModel):
    candidate_id: UUID
    job_id: UUID
    job_title: str
    headline: str | None = None
    summary: str
    skills_to_highlight: list[str] = Field(default_factory=list, max_length=20)
    experience_bullets: list[TailoredResumeBullet] = Field(default_factory=list, max_length=8)
    project_bullets: list[TailoredResumeBullet] = Field(default_factory=list, max_length=8)
    missing_evidence: list[str] = Field(default_factory=list, max_length=20)
    keyword_gaps: list[str] = Field(default_factory=list, max_length=20)
    estimated_word_count: int
    page_specification: str = "A4, single page; readable 10 pt body text"
    provider: str
    model: str
    requires_human_approval: bool = True
