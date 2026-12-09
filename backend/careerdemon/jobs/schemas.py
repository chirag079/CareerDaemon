"""Validated job-posting and compensation domain models."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field, HttpUrl, model_validator


class SalaryPeriod(StrEnum):
    YEAR = "year"
    MONTH = "month"
    HOUR = "hour"
    UNKNOWN = "unknown"


class SalarySource(StrEnum):
    EMPLOYER_POSTED = "employer_posted"
    RECRUITER_POSTED = "recruiter_posted"
    THIRD_PARTY_ESTIMATE = "third_party_estimate"
    UNKNOWN = "unknown"


class SalaryInfo(BaseModel):
    minimum: float | None = Field(default=None, ge=0)
    maximum: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    period: SalaryPeriod = SalaryPeriod.UNKNOWN
    source: SalarySource = SalarySource.UNKNOWN
    source_url: HttpUrl | None = None
    confidence: float = Field(default=0, ge=0, le=1)

    @model_validator(mode="after")
    def validate_range(self) -> "SalaryInfo":
        if self.minimum is not None and self.maximum is not None:
            if self.minimum > self.maximum:
                raise ValueError("Salary minimum cannot exceed maximum")
        if self.minimum is not None or self.maximum is not None:
            if not self.currency:
                raise ValueError("A salary amount requires an ISO currency code")
            if self.period == SalaryPeriod.UNKNOWN:
                raise ValueError("A salary amount requires a known pay period")
        return self


class JobPosting(BaseModel):
    external_id: str | None = None
    title: str = Field(min_length=2, max_length=250)
    company: str = Field(min_length=1, max_length=250)
    description: str = ""
    source_name: str = Field(min_length=1, max_length=100)
    source_url: HttpUrl
    application_url: HttpUrl | None = None
    location: str | None = None
    country: str | None = None
    work_mode: str | None = None
    employment_type: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    minimum_experience_years: float | None = Field(default=None, ge=0)
    maximum_experience_years: float | None = Field(default=None, ge=0)
    salary: SalaryInfo = Field(default_factory=SalaryInfo)
    posted_at: datetime | None = None
    first_seen_at: datetime | None = None
    is_open: bool | None = None
    evidence_urls: list[HttpUrl] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_experience_range(self) -> "JobPosting":
        if (
            self.minimum_experience_years is not None
            and self.maximum_experience_years is not None
            and self.minimum_experience_years > self.maximum_experience_years
        ):
            raise ValueError("Minimum experience cannot exceed maximum experience")
        return self
