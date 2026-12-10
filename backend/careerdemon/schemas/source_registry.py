"""Schemas for the persisted public ATS source registry."""
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

ATSProvider = Literal[
    "greenhouse", "lever", "ashby", "smartrecruiters", "workable",
    "recruitee", "personio", "teamtailor", "breezy",
    "remotive", "arbeitnow", "remoteok",
]


class DiscoverySourceCreate(BaseModel):
    provider: ATSProvider
    company_name: str = Field(min_length=1, max_length=240)
    board_id: str = Field(min_length=1, max_length=180)
    country: str | None = Field(default="India", max_length=120)
    company_website_url: HttpUrl | None = None
    careers_url: HttpUrl | None = None


class DiscoverySourceUpdate(BaseModel):
    enabled: bool


class DiscoverySourceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    provider: ATSProvider
    company_name: str
    board_id: str
    country: str | None
    company_website_url: str | None
    careers_url: str | None
    enabled: bool
    last_synced_at: datetime | None
    last_sync_error: str | None
