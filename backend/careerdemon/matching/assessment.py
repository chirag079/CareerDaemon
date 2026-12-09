"""Deterministic eligibility and profile-fit scoring.

LLMs may extract required skills from descriptions, but this module makes the final
arithmetic and hard eligibility checks without asking a model to guess.
"""

from __future__ import annotations

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from careerdemon.jobs.schemas import JobPosting
from careerdemon.profiles.schemas import CandidateProfile


class JobFitAssessment(BaseModel):
    fit_score: float = Field(ge=0, le=100)
    eligible: bool
    role_score: float = Field(ge=0, le=100)
    skills_score: float = Field(ge=0, le=100)
    experience_score: float = Field(ge=0, le=100)
    location_score: float = Field(ge=0, le=100)
    freshness_score: float = Field(ge=0, le=100)
    matched_skills: list[str]
    missing_skills: list[str]
    reasons: list[str]


def _normalize(value: str) -> str:
    return " ".join(value.casefold().replace("-", " ").replace("/", " ").split())


def _role_score(job_title: str, target_roles: list[str]) -> float:
    if not target_roles:
        return 50.0
    title = _normalize(job_title)
    best = 0.0
    title_tokens = set(title.split())
    for role in target_roles:
        normalized = _normalize(role)
        if normalized and normalized in title:
            return 100.0
        tokens = set(normalized.split())
        if tokens:
            overlap = len(tokens & title_tokens) / len(tokens)
            best = max(best, overlap * 100)
    return round(best, 2)


def _skills_score(required: list[str], profile: CandidateProfile) -> tuple[float, list[str], list[str]]:
    verified_skills = {
        _normalize(skill.name): skill
        for skill in profile.skills
        if skill.verified and skill.level in {"implemented", "practical", "theoretical"}
    }
    if not required:
        return 50.0, [], []
    matched: list[str] = []
    missing: list[str] = []
    for skill in required:
        normalized = _normalize(skill)
        if normalized in verified_skills:
            matched.append(skill)
        else:
            missing.append(skill)
    score = (len(matched) / len(required)) * 100
    return round(score, 2), matched, missing


def _experience_score(job: JobPosting, profile: CandidateProfile) -> tuple[float, bool]:
    minimum = job.minimum_experience_years
    maximum = job.maximum_experience_years
    years = profile.experience_years
    if minimum is not None and years < minimum:
        return 0.0, False
    if maximum is not None and years > maximum and minimum is not None:
        # A role may still accept a more experienced candidate; do not reject automatically.
        return 75.0, True
    return 100.0, True


def _location_score(job: JobPosting, profile: CandidateProfile) -> tuple[float, bool]:
    country = (job.country or "").strip().casefold()
    mode = (job.work_mode or "").strip().casefold()
    if not country or not mode:
        return 50.0, True
    is_india = country in {"india", "in"}
    if is_india:
        allowed = {item.casefold() for item in profile.india_work_modes}
        if mode in allowed:
            return 100.0, True
        return 0.0, False
    if profile.remote_only_outside_india:
        if mode == profile.international_work_mode.casefold():
            return 100.0, True
        return 0.0, False
    return 100.0, True


def _freshness_score(job: JobPosting, now: datetime) -> float:
    if job.posted_at is None:
        return 50.0
    posted_at = job.posted_at
    if posted_at.tzinfo is None:
        posted_at = posted_at.replace(tzinfo=UTC)
    age_days = max(0, (now - posted_at.astimezone(UTC)).total_seconds() / 86400)
    if age_days <= 3:
        return 100.0
    if age_days <= 7:
        return 80.0
    if age_days <= 14:
        return 60.0
    if age_days <= 30:
        return 30.0
    return 0.0


def assess_job_fit(
    job: JobPosting,
    profile: CandidateProfile,
    *,
    now: datetime | None = None,
) -> JobFitAssessment:
    """Score a job against the approved candidate profile and report hard blockers."""
    current_time = now or datetime.now(UTC)
    role = _role_score(job.title, profile.target_roles)
    skills, matched, missing = _skills_score(job.required_skills, profile)
    experience, experience_eligible = _experience_score(job, profile)
    location, location_eligible = _location_score(job, profile)
    freshness = _freshness_score(job, current_time)

    fit_score = round(
        role * 0.30
        + skills * 0.35
        + experience * 0.20
        + location * 0.10
        + freshness * 0.05,
        2,
    )
    reasons: list[str] = []
    if missing:
        reasons.append("Missing verified skills: " + ", ".join(missing))
    if not experience_eligible:
        reasons.append("Minimum experience requirement exceeds the candidate profile.")
    if not location_eligible:
        reasons.append("Work mode is incompatible with the location preference.")
    if job.is_open is False:
        reasons.append("The vacancy is marked closed.")
    if not job.country or not job.work_mode:
        reasons.append("Location or work mode needs manual verification.")

    return JobFitAssessment(
        fit_score=fit_score,
        eligible=experience_eligible and location_eligible and job.is_open is not False,
        role_score=role,
        skills_score=skills,
        experience_score=experience,
        location_score=location,
        freshness_score=freshness,
        matched_skills=matched,
        missing_skills=missing,
        reasons=reasons,
    )
