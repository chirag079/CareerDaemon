"""Request and response contracts for multi-board discovery and verification."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class JobBoardSourceInput(BaseModel):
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


class JobDiscoverySyncRequest(BaseModel):
    sources: list[JobBoardSourceInput] = Field(min_length=1, max_length=30)


class SourceSyncOutcome(BaseModel):
    provider: str
    company_name: str
    fetched: int = 0
    created: int = 0
    updated: int = 0
    error: str | None = None


class JobDiscoverySyncResult(BaseModel):
    sources: list[SourceSyncOutcome]
    fetched: int
    created: int
    updated: int
    failed_sources: int


class JobVerificationResult(BaseModel):
    job_id: UUID
    url: str
    verification_status: Literal["verified", "expired", "unknown"]
    http_status: int | None = None
    note: str
    checked_at: str


class JobVerificationBatchRequest(BaseModel):
    job_ids: list[UUID] = Field(min_length=1, max_length=100)


class JobVerificationBatchResult(BaseModel):
    checked: int
    verified: int
    expired: int
    unknown: int
    results: list[JobVerificationResult]
