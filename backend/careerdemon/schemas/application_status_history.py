"""Read schema for application status audit events."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

ApplicationStatusValue = Literal[
    "saved", "applied", "interview", "offer", "rejected", "withdrawn"
]


class ApplicationStatusEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    application_id: UUID
    from_status: ApplicationStatusValue | None
    to_status: ApplicationStatusValue
    changed_by: str
    note: str | None
    changed_at: datetime
