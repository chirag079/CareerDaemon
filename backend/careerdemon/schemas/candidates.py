"""Request and response schemas for candidate profiles."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from careerdemon.schemas.resumes import ResumeEducation, ResumeExperience, ResumeProject


class CandidateProfileCreate(BaseModel):
    """Fields required to create a candidate's canonical profile."""

    full_name: str = Field(min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=320)
    headline: str | None = Field(default=None, max_length=240)
    profile_summary: str | None = None
    target_roles: list[str] = Field(default_factory=list, max_length=30)
    preferred_countries: list[str] = Field(default_factory=lambda: ["India"], max_length=30)
    preferred_work_modes: list[str] = Field(
        default_factory=lambda: ["onsite", "hybrid", "remote"], max_length=3
    )

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("full_name cannot be blank")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("email must be a valid email address")
        return normalized


class CandidateProfileUpdate(BaseModel):
    """Fields that may be changed without replacing the entire profile."""

    full_name: str | None = Field(default=None, min_length=1, max_length=160)
    email: str | None = Field(default=None, max_length=320)
    headline: str | None = Field(default=None, max_length=240)
    profile_summary: str | None = None
    master_resume_text: str | None = None
    target_roles: list[str] | None = Field(default=None, max_length=30)
    preferred_countries: list[str] | None = Field(default=None, max_length=30)
    preferred_work_modes: list[str] | None = Field(default=None, max_length=3)

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("full_name cannot be blank")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        normalized = value.strip().lower()
        if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
            raise ValueError("email must be a valid email address")
        return normalized


class CandidateSkillInput(BaseModel):
    """A candidate skill and optional self-reported proficiency."""

    name: str = Field(min_length=1, max_length=120)
    proficiency_level: str | None = Field(default=None, max_length=40)
    years_experience: Decimal | None = Field(default=None, ge=0, le=99.9)

    @field_validator("name")
    @classmethod
    def normalize_skill_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("skill name cannot be blank")
        return value


class CandidateSkillRead(BaseModel):
    """A normalized skill attached to a candidate."""

    name: str
    proficiency_level: str | None
    years_experience: Decimal | None


class CandidateProfileRead(BaseModel):
    """Public API representation of a candidate profile."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    full_name: str
    email: str | None
    headline: str | None
    profile_summary: str | None
    master_resume_text: str | None
    target_roles: list[str]
    preferred_countries: list[str]
    preferred_work_modes: list[str]
    skills: list[CandidateSkillRead] = Field(default_factory=list)
    experience: list[ResumeExperience] = Field(default_factory=list)
    education: list[ResumeEducation] = Field(default_factory=list)
    projects: list[ResumeProject] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
