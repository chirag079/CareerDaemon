"""Structured, source-grounded resume analysis contracts."""

from pydantic import BaseModel, Field


class ResumeSkill(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    proficiency_level: str | None = None
    evidence: str = Field(min_length=1, max_length=500)


class ResumeExperience(BaseModel):
    company: str | None = None
    title: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    responsibilities: list[str] = Field(default_factory=list)
    evidence: str = Field(min_length=1, max_length=1000)


class ResumeEducation(BaseModel):
    institution: str | None = None
    qualification: str | None = None
    field_of_study: str | None = None
    graduation_date: str | None = None
    evidence: str = Field(min_length=1, max_length=1000)


class ResumeProject(BaseModel):
    name: str
    description: str
    technologies: list[str] = Field(default_factory=list)
    evidence: str = Field(min_length=1, max_length=1000)


class ResumeAnalysis(BaseModel):
    """A reviewable extraction; evidence must be traceable to resume text."""

    summary: str | None = None
    skills: list[ResumeSkill] = Field(default_factory=list)
    experience: list[ResumeExperience] = Field(default_factory=list)
    education: list[ResumeEducation] = Field(default_factory=list)
    projects: list[ResumeProject] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    missing_or_unclear: list[str] = Field(default_factory=list)
