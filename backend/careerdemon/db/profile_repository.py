"""Persistence for the user's explicitly approved candidate profile."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from careerdemon.db.models import CandidateProfileRecord
from careerdemon.profiles.schemas import CandidateProfile


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_active(self) -> CandidateProfileRecord | None:
        return await self.session.scalar(
            select(CandidateProfileRecord)
            .where(CandidateProfileRecord.is_active.is_(True))
            .order_by(CandidateProfileRecord.updated_at.desc())
            .limit(1)
        )

    async def save_active(self, profile: CandidateProfile) -> CandidateProfileRecord:
        current = await self.get_active()
        if current is None:
            current = CandidateProfileRecord(
                profile_data=profile.model_dump(mode="json"),
                is_active=True,
            )
            self.session.add(current)
        else:
            current.profile_data = profile.model_dump(mode="json")
        await self.session.flush()
        return current
