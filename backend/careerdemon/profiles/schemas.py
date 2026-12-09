"""Candidate profile schemas with explicit evidence and job-search preferences."""

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class SkillLevel(StrEnum):
    IMPLEMENTED = "implemented"
    PRACTICAL = "practical"
    THEORETICAL = "theoretical"
    LEARNING = "learning"


class SkillEvidence(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    level: SkillLevel
    evidence: str | None = Field(default=None, max_length=500)
    verified: bool = False

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return " ".join(value.strip().split())


class CandidateProfile(BaseModel):
    """The profile used for matching; it is populated from user-approved information."""

    target_roles: list[str] = Field(default_factory=list)
    skills: list[SkillEvidence] = Field(default_factory=list)
    experience_years: float = Field(default=0, ge=0, le=60)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    preferred_countries: list[str] = Field(default_factory=lambda: ["India"])
    india_work_modes: list[str] = Field(default_factory=lambda: ["onsite", "hybrid", "remote"])
    international_work_mode: str = "remote"
    remote_only_outside_india: bool = True
    minimum_salary_inr: float | None = Field(default=None, ge=0)
