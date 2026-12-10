"""Schemas for saved discovery boards and source-grounded recruiter contacts."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, field_validator


class DiscoverySourceCreate(BaseModel):
    provider: Literal[
        "greenhouse", "lever", "ashby", "smartrecruiters", "workable",
        "recruitee", "personio", "teamtailor", "breezy",
        "remotive", "arbeitnow", "remoteok",
    ]
    company_name: str = Field(min_length=1, max_length=240)
    board_id: str = Field(min_length=1, max_length=180)
    country: str | None = Field(default="India", max_length=120)
    company_website_url: HttpUrl | None = None
    careers_url: HttpUrl | None = None
    enabled: bool = True

    @field_validator("company_name", "board_id")
    @classmethod
    def normalize_text(cls, value: str) -> str:
        value = " ".join(value.strip().split())
        if not value:
            raise ValueError("value cannot be blank")
        return value

    @field_validator("board_id")
    @classmethod
    def validate_board_id(cls, value: str) -> str:
        if "/" in value or "://" in value:
            raise ValueError("board_id must be a board slug, not a URL")
        return value


class DiscoverySourceUpdate(BaseModel):
    enabled: bool


class DiscoverySourceRead(BaseModel):
    id: UUID
    provider: str
    company_name: str
    board_id: str
    country: str | None
    company_website_url: str | None
    careers_url: str | None
    enabled: bool
    last_synced_at: datetime | None
    last_sync_error: str | None
    created_at: datetime
    updated_at: datetime


class RecruiterContactRead(BaseModel):
    id: UUID
    job_id: UUID
    company_name: str | None
    job_title: str
    contact_name: str | None
    email: str
    contact_type: str
    confidence: Literal["high", "medium"]
    source_url: str
    evidence_excerpt: str
    created_at: datetime


class RecruiterExtractionResult(BaseModel):
    job_id: UUID
    discovered: int
    contacts: list[RecruiterContactRead]
    note: str
