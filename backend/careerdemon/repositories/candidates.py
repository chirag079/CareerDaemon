"""Persistence operations for candidate profiles."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from careerdemon.database.models import CandidateProfile


class CandidateRepository:
    """Queries and writes candidate profiles without committing transactions."""

    @staticmethod
    def get_by_id(session: Session, candidate_id: UUID) -> CandidateProfile | None:
        return session.get(CandidateProfile, candidate_id)

    @staticmethod
    def get_by_email(session: Session, email: str) -> CandidateProfile | None:
        statement = select(CandidateProfile).where(CandidateProfile.email == email)
        return session.scalar(statement)

    @staticmethod
    def create(session: Session, candidate: CandidateProfile) -> CandidateProfile:
        session.add(candidate)
        session.flush()
        return candidate
