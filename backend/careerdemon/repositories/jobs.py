"""Persistence operations for discovered job postings."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from careerdemon.database.models import JobPosting


class JobPostingRepository:
    """Queries and writes job postings while leaving commits to the caller."""

    @staticmethod
    def get_by_id(session: Session, job_id: UUID) -> JobPosting | None:
        return session.get(JobPosting, job_id)

    @staticmethod
    def get_by_canonical_url(session: Session, canonical_url: str) -> JobPosting | None:
        statement = select(JobPosting).where(JobPosting.canonical_url == canonical_url)
        return session.scalar(statement)

    @staticmethod
    def create(session: Session, job: JobPosting) -> JobPosting:
        session.add(job)
        session.flush()
        return job

    @staticmethod
    def list_active(
        session: Session,
        *,
        country: str | None = None,
        work_mode: str | None = None,
        role: str | None = None,
        keyword: str | None = None,
        max_experience_years: float | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[JobPosting]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        if offset < 0:
            raise ValueError("offset cannot be negative")

        statement = select(JobPosting).where(JobPosting.status == "active")
        if country:
            statement = statement.where(JobPosting.country == country)
        if work_mode:
            statement = statement.where(JobPosting.work_mode == work_mode)
        if role:
            role_pattern = f"%{role.strip()}%"
            statement = statement.where(JobPosting.title.ilike(role_pattern))
        if keyword:
            keyword_pattern = f"%{keyword.strip()}%"
            statement = statement.where(
                or_(
                    JobPosting.title.ilike(keyword_pattern),
                    JobPosting.description_text.ilike(keyword_pattern),
                )
            )
        if max_experience_years is not None:
            statement = statement.where(
                or_(
                    JobPosting.experience_min_years <= max_experience_years,
                    JobPosting.experience_max_years <= max_experience_years,
                    JobPosting.experience_min_years.is_(None)
                    & JobPosting.experience_max_years.is_(None),
                )
            )
        statement = statement.order_by(
            JobPosting.posted_at.desc().nullslast(),
            JobPosting.first_seen_at.desc(),
        )
        statement = statement.offset(offset).limit(limit)
        return list(session.scalars(statement).all())
