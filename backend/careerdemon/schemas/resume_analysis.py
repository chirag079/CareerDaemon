"""API response contracts for AI resume analysis."""

from uuid import UUID

from pydantic import BaseModel

from careerdemon.schemas.resumes import ResumeAnalysis


class ResumeAnalysisResult(BaseModel):
    candidate_id: UUID
    analysis: ResumeAnalysis
    provider: str
    model: str
    source_text_length: int
