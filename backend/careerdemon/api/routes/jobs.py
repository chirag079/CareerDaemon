"""Job discovery endpoints for configured public Greenhouse and Lever boards."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from careerdemon.db.repositories import JobRepository
from careerdemon.db.session import get_db_session
from careerdemon.jobs.schemas import JobPosting
from careerdemon.profiles.schemas import CandidateProfile
from careerdemon.workflow.graph import build_job_hunt_graph
from careerdemon.sources.base import JobSourceError
from careerdemon.sources.greenhouse import GreenhouseConnector
from careerdemon.sources.lever import LeverConnector

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])


class SourceBoard(BaseModel):
    provider: Literal["greenhouse", "lever"]
    board_id: str = Field(min_length=1, max_length=100)
    company_name: str = Field(min_length=1, max_length=250)

    @field_validator("board_id")
    @classmethod
    def validate_board_id(cls, value: str) -> str:
        import re

        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", value):
            raise ValueError("Board identifier contains unsupported characters")
        return value


class DiscoveryRequest(BaseModel):
    sources: list[SourceBoard] = Field(min_length=1, max_length=25)
    limit_per_source: int = Field(default=100, ge=1, le=100)


class ScanRequest(DiscoveryRequest):
    profile: CandidateProfile = Field(default_factory=CandidateProfile)
    fx_to_inr: dict[str, float] = Field(default_factory=lambda: {"INR": 1.0})


def _serialize_job(job) -> dict:
    return {
        "id": str(job.id),
        "title": job.title,
        "company": job.company,
        "source_name": job.source_name,
        "source_url": job.source_url,
        "application_url": job.application_url,
        "location": job.location,
        "country": job.country,
        "work_mode": job.work_mode,
        "salary": {
            "minimum": float(job.salary_minimum) if job.salary_minimum is not None else None,
            "maximum": float(job.salary_maximum) if job.salary_maximum is not None else None,
            "currency": job.salary_currency,
            "period": job.salary_period,
            "source": job.salary_source,
        },
        "posted_at": job.posted_at.isoformat() if job.posted_at else None,
        "is_open": job.is_open,
    }


@router.post("/discover")
async def discover_jobs(
    payload: DiscoveryRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    discovered: list[JobPosting] = []
    errors: list[dict[str, str]] = []

    for source in payload.sources:
        connector = (
            GreenhouseConnector()
            if source.provider == "greenhouse"
            else LeverConnector()
        )
        try:
            jobs = await connector.fetch_jobs(
                source.board_id,
                company_name=source.company_name,
                limit=payload.limit_per_source,
            )
            discovered.extend(jobs)
        except (JobSourceError, ValueError) as exc:
            errors.append(
                {
                    "provider": source.provider,
                    "board_id": source.board_id,
                    "error": str(exc),
                }
            )
        finally:
            await connector.close()

    if not discovered and errors:
        raise HTTPException(status_code=502, detail={"source_errors": errors})

    repository = JobRepository(session)
    inserted, updated = await repository.upsert_many(discovered)
    await session.commit()
    return {
        "discovered": len(discovered),
        "inserted": inserted,
        "updated": updated,
        "source_errors": errors,
    }


@router.post("/scan")
async def scan_and_rank_jobs(
    payload: ScanRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    graph = build_job_hunt_graph()
    state = await graph.ainvoke(
        {
            "source_configs": [
                {
                    "provider": source.provider,
                    "board_id": source.board_id,
                    "company_name": source.company_name,
                    "limit": str(payload.limit_per_source),
                }
                for source in payload.sources
            ],
            "profile": payload.profile.model_dump(mode="json"),
            "fx_to_inr": payload.fx_to_inr,
        }
    )
    valid_jobs = [JobPosting.model_validate(item) for item in state.get("jobs", [])]
    repository = JobRepository(session)
    inserted, updated = await repository.upsert_many(valid_jobs)
    await session.commit()
    return {
        "discovered": len(state.get("raw_jobs", [])),
        "validated": len(valid_jobs),
        "inserted": inserted,
        "updated": updated,
        "ranked_jobs": state.get("ranked_jobs", []),
        "errors": state.get("errors", []),
    }


@router.get("")
async def list_jobs(
    limit: int = 100,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    repository = JobRepository(session)
    jobs = await repository.list_recent(limit=limit)
    return {"count": len(jobs), "jobs": [_serialize_job(job) for job in jobs]}
