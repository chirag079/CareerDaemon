"""Database repositories for idempotent job ingestion."""

from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerdemon.db.models import JobRecord
from careerdemon.jobs.schemas import JobPosting


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    @staticmethod
    def _content_hash(job: JobPosting) -> str:
        normalized = " ".join(job.description.casefold().split())
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    @staticmethod
    def _values(job: JobPosting) -> dict[str, Any]:
        salary = job.salary
        return {
            "external_id": job.external_id,
            "title": job.title,
            "company": job.company,
            "description": job.description,
            "source_name": job.source_name,
            "source_url": str(job.source_url),
            "application_url": str(job.application_url) if job.application_url else None,
            "location": job.location,
            "country": job.country,
            "work_mode": job.work_mode,
            "employment_type": job.employment_type,
            "minimum_experience_years": job.minimum_experience_years,
            "maximum_experience_years": job.maximum_experience_years,
            "required_skills": job.required_skills,
            "salary_minimum": salary.minimum,
            "salary_maximum": salary.maximum,
            "salary_currency": salary.currency,
            "salary_period": salary.period.value,
            "salary_source": salary.source.value,
            "salary_confidence": salary.confidence,
            "posted_at": job.posted_at,
            "is_open": job.is_open,
            "content_hash": JobRepository._content_hash(job),
            "raw_data": job.model_dump(mode="json"),
        }

    async def upsert_many(self, jobs: list[JobPosting]) -> tuple[int, int]:
        """Insert new source URLs or update matching source records; commit is caller-owned."""
        inserted = 0
        updated = 0
        for job in jobs:
            identity = JobRecord.source_url == str(job.source_url)
            if job.external_id:
                identity = or_(
                    identity,
                    and_(
                        JobRecord.source_name == job.source_name,
                        JobRecord.external_id == job.external_id,
                    ),
                )
            existing = await self.session.scalar(select(JobRecord).where(identity))
            values = self._values(job)
            if existing is None:
                self.session.add(JobRecord(**values))
                inserted += 1
            else:
                for key, value in values.items():
                    setattr(existing, key, value)
                updated += 1
        await self.session.flush()
        return inserted, updated

    async def list_recent(self, *, limit: int = 100) -> list[JobRecord]:
        result = await self.session.scalars(
            select(JobRecord).order_by(JobRecord.posted_at.desc().nullslast()).limit(limit)
        )
        return list(result.all())
