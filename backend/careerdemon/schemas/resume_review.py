"""Request contract for explicitly approved resume-derived profile updates."""

from pydantic import BaseModel, Field, field_validator, model_validator

from careerdemon.schemas.candidates import CandidateSkillInput
from careerdemon.schemas.resumes import ResumeEducation, ResumeExperience, ResumeProject


class ResumeReviewApplyRequest(BaseModel):
    """Only caller-reviewed values are eligible to update the canonical profile."""

    profile_summary: str | None = Field(default=None, min_length=1)
    skills: list[CandidateSkillInput] | None = Field(default=None, min_length=1)
    experience: list[ResumeExperience] | None = None
    education: list[ResumeEducation] | None = None
    projects: list[ResumeProject] | None = None

    @field_validator("skills")
    @classmethod
    def reject_duplicate_skills(
        cls, value: list[CandidateSkillInput] | None
    ) -> list[CandidateSkillInput] | None:
        if value is None:
            return None
        names = [item.name.casefold() for item in value]
        if len(names) != len(set(names)):
            raise ValueError("Approved skills must not contain duplicates.")
        return value

    @model_validator(mode="after")
    def require_at_least_one_approved_field(self):
        if not self.model_fields_set.intersection(
            {"profile_summary", "skills", "experience", "education", "projects"}
        ):
            raise ValueError("Approve at least one resume section before applying.")
        return self
