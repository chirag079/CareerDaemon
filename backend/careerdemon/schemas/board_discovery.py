"""Schemas for persisted ATS board discovery candidates."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class BoardDiscoveryRequest(BaseModel):
    company_name: str = Field(min_length=1, max_length=240)
    careers_url: HttpUrl
    country: str | None = Field(default="India", max_length=120)
    company_website_url: HttpUrl | None = None


class BoardCandidateRead(BaseModel):
    id: UUID
    company_name: str
    provider: Literal[
        "greenhouse", "lever", "ashby", "smartrecruiters", "workable",
        "recruitee", "personio", "teamtailor", "breezy",
    ]
    board_id: str
    board_url: str
    careers_url: str
    company_website_url: str | None
    country: str | None
    evidence_excerpt: str
    verified: bool
    verification_http_status: int | None
    discovered_job_count: int | None
    verification_note: str
    status: Literal["pending", "added", "dismissed"]
    created_at: datetime
    updated_at: datetime
