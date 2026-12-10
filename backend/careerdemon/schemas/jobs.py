"""Validation schemas for normalized job ingestion and discovery."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class CompanyIngestInput(BaseModel):
    """Company identity and optional public web properties."""

    name: str = Field(min_length=1, max_length=240)
    website_url: str | None = Field(default=None, max_length=2048)
    careers_url: str | None = Field(default=None, max_length=2048)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("company name cannot be blank")
        return value


class JobSourceIngestInput(BaseModel):
    """Provenance for a supported public job source."""

    name: str = Field(min_length=1, max_length=160)
    source_type: Literal[
        "greenhouse", "lever", "ashby", "smartrecruiters", "workable",
        "recruitee", "personio", "teamtailor", "breezy",
        "remotive", "arbeitnow", "remoteok", "company_careers", "manual",
    ]
    base_url: str = Field(min_length=1, max_length=2048)
    terms_url: str | None = Field(default=None, max_length=2048)
    is_enabled: bool = True

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("source name cannot be blank")
        return value


class JobPostingIngestInput(BaseModel):
    """A source-independent job posting payload."""

    external_id: str | None = Field(default=None, max_length=240)
    title: str = Field(min_length=1, max_length=300)
    description_text: str | None = None
    canonical_url: str = Field(min_length=1, max_length=2048)
    application_url: str | None = Field(default=None, max_length=2048)
    location: str | None = Field(default=None, max_length=300)
    country: str | None = Field(default=None, max_length=120)
    work_mode: Literal["onsite", "hybrid", "remote"] | None = None
    employment_type: str | None = Field(default=None, max_length=60)
    experience_min_years: float | None = Field(default=None, ge=0, le=60)
    experience_max_years: float | None = Field(default=None, ge=0, le=60)
    salary_min: Decimal | None = Field(default=None, ge=0)
    salary_max: Decimal | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    posted_at: datetime | None = None
    raw_payload: dict = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise ValueError("job title cannot be blank")
        return value

    @field_validator("canonical_url")
    @classmethod
    def validate_canonical_url(cls, value: str) -> str:
        from urllib.parse import urlsplit

        parsed = urlsplit(value.strip())
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("canonical_url must be an absolute HTTP or HTTPS URL")
        return value.strip()

    @field_validator("application_url")
    @classmethod
    def validate_application_url(cls, value: str | None) -> str | None:
        from careerdemon.services.application_destination import normalize_application_url

        return normalize_application_url(value)

    @field_validator("salary_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else None

    @field_validator("experience_max_years", "salary_max")
    @classmethod
    def validate_maximums(cls, value, info):
        minimum_field = (
            "experience_min_years"
            if info.field_name == "experience_max_years"
            else "salary_min"
        )
        minimum = info.data.get(minimum_field)
        if value is not None and minimum is not None and value < minimum:
            raise ValueError(f"{info.field_name} cannot be lower than its minimum")
        return value


class JobIngestRequest(BaseModel):
    """A normalized job plus the company and source that supplied it."""

    company: CompanyIngestInput
    source: JobSourceIngestInput
    job: JobPostingIngestInput


class JobPostingRead(BaseModel):
    """Public representation of a persisted job posting."""

    id: UUID
    company_name: str | None
    source_name: str | None
    external_id: str | None
    title: str
    description_text: str | None
    canonical_url: str
    location: str | None
    country: str | None
    work_mode: str | None
    employment_type: str | None
    experience_min_years: float | None
    experience_max_years: float | None
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    posted_at: datetime | None
    first_seen_at: datetime
    last_verified_at: datetime | None
    status: str
    verification_status: str = "pending"
    verification_http_status: int | None = None
    verification_note: str | None = None
    verification_checked_at: datetime | None = None
    application_url: str | None = None
    application_provider: str | None = None
    application_destination_type: str = "not_provided"


class ApplicationDestinationUpdate(BaseModel):
    """Set or clear the shared employer/ATS destination."""

    application_url: str | None = Field(..., max_length=2048)


class ApplicationDestinationUpdateResult(BaseModel):
    """Destination update result and the count of tracker links refreshed."""

    job_id: UUID
    application_url: str | None
    application_provider: str | None
    application_destination_type: str
    applications_updated: int
    note: str


class JobIngestResult(BaseModel):
    """Result of an idempotent job ingestion operation."""

    created: bool
    job: JobPostingRead


class GreenhouseSyncRequest(BaseModel):
    """Configuration for syncing one public Greenhouse job board."""

    company_name: str = Field(min_length=1, max_length=240)
    board_token: str = Field(min_length=1, max_length=160)
    country: str | None = Field(default=None, max_length=120)
    company_website_url: str | None = Field(default=None, max_length=2048)
    careers_url: str | None = Field(default=None, max_length=2048)

    @field_validator("company_name", "board_token")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value cannot be blank")
        return value


class LeverSyncRequest(BaseModel):
    """Configuration for syncing one public Lever job site."""

    company_name: str = Field(min_length=1, max_length=240)
    site: str = Field(min_length=1, max_length=160)
    country: str | None = Field(default=None, max_length=120)
    company_website_url: str | None = Field(default=None, max_length=2048)
    careers_url: str | None = Field(default=None, max_length=2048)

    @field_validator("company_name", "site")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("value cannot be blank")
        return value


class JobSyncResult(BaseModel):
    """Counts returned after a successful provider sync."""

    fetched: int
    created: int
    updated: int
