"""Persistence operations for candidate applications."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careerdemon.database.models import Application


class ApplicationRepository:
    """Application queries with database-backed duplicate protection."""

    @staticmethod
    def get_for_candidate_and_job(
        session: Session, candidate_id: UUID, job_id: UUID
    ) -> Application | None:
        statement = select(Application).where(
            Application.candidate_profile_id == candidate_id,
            Application.job_posting_id == job_id,
        )
        return session.scalar(statement)

    @classmethod
    def create_if_missing(
        cls,
        session: Session,
        *,
        candidate_id: UUID,
        job_id: UUID,
        status: str = "saved",
    ) -> tuple[Application, bool]:
        """Return (application, created); savepoint handles concurrent duplicate inserts."""
        existing = cls.get_for_candidate_and_job(session, candidate_id, job_id)
        if existing is not None:
            return existing, False

        application = Application(
            candidate_profile_id=candidate_id,
            job_posting_id=job_id,
            status=status,
        )
        try:
            with session.begin_nested():
                session.add(application)
                session.flush()
            return application, True
        except IntegrityError:
            existing = cls.get_for_candidate_and_job(session, candidate_id, job_id)
            if existing is None:
                raise
            return existing, False
