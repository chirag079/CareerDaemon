"""Shared typed contracts for model routing."""

from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class TaskType(StrEnum):
    JOB_EXTRACTION = "job_extraction"
    JOB_CLASSIFICATION = "job_classification"
    RESUME_MATCHING = "resume_matching"
    RESUME_REWRITE = "resume_rewrite"
    COMPLEX_REASONING = "complex_reasoning"
    RECRUITER_MESSAGE = "recruiter_message"
    APPLICATION_ANSWER = "application_answer"
    CRITICAL_REVIEW = "critical_review"


class ModelRequest(BaseModel):
    task: TaskType
    system_prompt: str = ""
    user_prompt: str
    temperature: float = Field(default=0.1, ge=0, le=2)
    max_output_tokens: int = Field(default=1200, ge=1, le=8192)
    high_reasoning: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class ModelResponse(BaseModel):
    content: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_inr: float = 0.0
    fallback_used: bool = False


class ModelProvider(Protocol):
    name: str

    async def generate(self, request: ModelRequest) -> ModelResponse:
        """Generate a response or raise a provider-specific exception."""
