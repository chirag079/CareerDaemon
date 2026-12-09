"""Deterministic candidate-to-job matching service."""

import re
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from careerdemon.database.models import (
    CandidateProfile,
    CandidateSkill,
    JobPosting,
    JobSkill,
)


@dataclass(frozen=True)
class JobMatch:
    """A job plus an explainable match score and evidence."""

    job: JobPosting
    score: int
    matched_roles: list[str]
    matched_skills: list[str]
    reasons: list[str]


def _contains_phrase(text: str, phrase: str) -> bool:
    """Match a phrase without accidentally matching inside a larger word."""
    escaped = re.escape(phrase.strip())
    return bool(re.search(rf"(?<![\\w]){escaped}(?![\\w])", text, re.IGNORECASE))


def get_candidate_job_matches(
    session: Session,
    candidate_id: UUID,
    *,
    limit: int = 20,
) -> list[JobMatch] | None:
    """Rank active jobs using candidate roles, skills and work preferences.

    Weights: role relevance 40%, skill overlap 40%, location/work-mode fit 20%.
    Experience is intentionally not scored because the current candidate profile
    has no overall years-of-experience field.
    """
    candidate_statement = (
        select(CandidateProfile)
        .options(selectinload(CandidateProfile.skills).selectinload(CandidateSkill.skill))
        .where(CandidateProfile.id == candidate_id)
    )
    candidate = session.scalar(candidate_statement)
    if candidate is None:
        return None

    job_statement = (
        select(JobPosting)
        .options(
            selectinload(JobPosting.company),
            selectinload(JobPosting.source),
            selectinload(JobPosting.skills).selectinload(JobSkill.skill),
        )
        .where(JobPosting.status == "active")
        .order_by(JobPosting.posted_at.desc().nullslast(), JobPosting.first_seen_at.desc())
    )
    jobs = session.scalars(job_statement).unique().all()

    target_roles = [role.strip() for role in candidate.target_roles if role.strip()]
    candidate_skills = [entry.skill.name for entry in candidate.skills]
    preferred_countries = {value.casefold() for value in candidate.preferred_countries}
    preferred_modes = {value.casefold() for value in candidate.preferred_work_modes}

    matches: list[JobMatch] = []
    for job in jobs:
        title = job.title.casefold()
        description = (job.description_text or "").casefold()
        role_hits = [role for role in target_roles if _contains_phrase(title, role)]
        role_score = 40 if role_hits else 0

        job_skill_names = {entry.skill.name.casefold() for entry in job.skills}
        matched_skills = []
        searchable_text = f"{title} {description}"
        for skill in candidate_skills:
            normalized = skill.casefold()
            if normalized in job_skill_names or _contains_phrase(searchable_text, normalized):
                matched_skills.append(skill)
        skill_score = (
            round(40 * len(matched_skills) / len(candidate_skills))
            if candidate_skills
            else 0
        )

        country_match = bool(
            job.country and job.country.casefold() in preferred_countries
        )
        mode_match = bool(job.work_mode and job.work_mode.casefold() in preferred_modes)
        location_score = (10 if country_match else 0) + (10 if mode_match else 0)

        reasons = []
        if role_hits:
            reasons.append("Role matches target role: " + ", ".join(role_hits))
        if matched_skills:
            reasons.append("Matching skills: " + ", ".join(matched_skills))
        if country_match:
            reasons.append(f"Country matches preference: {job.country}")
        if mode_match:
            reasons.append(f"Work mode matches preference: {job.work_mode}")
        if not reasons:
            reasons.append("No direct profile match found; review the job manually.")

        matches.append(
            JobMatch(
                job=job,
                score=role_score + skill_score + location_score,
                matched_roles=role_hits,
                matched_skills=matched_skills,
                reasons=reasons,
            )
        )

    matches.sort(
        key=lambda item: (
            -item.score,
            -(item.job.posted_at.timestamp() if item.job.posted_at else 0),
            -item.job.first_seen_at.timestamp(),
        )
    )
    return matches[:limit]
