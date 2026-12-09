"""Candidate profile endpoints; updates are always user initiated."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from careerdemon.db.profile_repository import ProfileRepository
from careerdemon.db.session import get_db_session
from careerdemon.profiles.schemas import CandidateProfile

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])


@router.get("")
async def get_profile(session: AsyncSession = Depends(get_db_session)) -> dict:
    record = await ProfileRepository(session).get_active()
    if record is None:
        return {"profile_id": None, "profile": CandidateProfile().model_dump(mode="json")}
    return {"profile_id": str(record.id), "profile": record.profile_data}


@router.put("")
async def update_profile(
    profile: CandidateProfile,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    record = await ProfileRepository(session).save_active(profile)
    await session.commit()
    return {"profile_id": str(record.id), "profile": record.profile_data}
