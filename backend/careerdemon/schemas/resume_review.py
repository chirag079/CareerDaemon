"""Request contract for explicitly approved resume-derived profile updates."""

from pydantic import BaseModel, Field, model_validator

from careerdemon.schemas.candidates import CandidateSkillInput


class ResumeReviewApplyRequest(BaseModel):
    """Only caller-reviewed values are eligible to update the canonical profile."""

    profile_summary: str | None = Field(default=None, min_length=1)
    skills: list[CandidateSkillInput] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def require_at_least_one_approved_field(self):
        if not self.model_fields_set.intersection({"profile_summary", "skills"}):
            raise ValueError("Approve at least one profile_summary or skills field.")
        return self
