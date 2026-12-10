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

MAX_FRESHER_EXPERIENCE_YEARS = 2
MIN_MATCH_SCORE = 20
SENIOR_TITLE_TERMS = (
    "senior",
    "sr.",
    "staff",
    "principal",
    "lead",
    "manager",
    "director",
    "head of",
    "chief",
    "architect",
)


@dataclass(frozen=True)
class JobMatch:
    """A job plus an explainable match score and evidence."""

    job: JobPosting
    score: int
    matched_roles: list[str]
    matched_skills: list[str]
    reasons: list[str]


@dataclass(frozen=True)
class JobExclusion:
    """A job excluded by an explicit deterministic fresher-fit gate."""

    job: JobPosting
    reasons: list[str]


@dataclass(frozen=True)
class JobMatchReport:
    """All considered active jobs split into matches and rule-based exclusions."""

    matches: list[JobMatch]
    excluded_jobs: list[JobExclusion]


def _contains_phrase(text: str, phrase: str) -> bool:
    """Match a phrase without accidentally matching inside a larger word."""
    escaped = re.escape(phrase.strip())
    return bool(re.search(rf"(?<![\w]){escaped}(?![\w])", text, re.IGNORECASE))


def _is_senior_title(title: str) -> bool:
    """Reject clearly senior titles while avoiding ambiguous level suffixes."""
    normalized = title.casefold()
    return any(_contains_phrase(normalized, term) for term in SENIOR_TITLE_TERMS)


def _exceeds_fresher_experience(job: JobPosting) -> bool:
    """Reject a role only when its stated minimum exceeds the fresher experience cap."""
    return (
        job.experience_min_years is not None
        and job.experience_min_years > MAX_FRESHER_EXPERIENCE_YEARS
    )


def _experience_reason(job: JobPosting) -> str:
    """Explain the experience range without interpreting a range's maximum as a minimum."""
    if job.experience_min_years is None and job.experience_max_years is None:
        return "Experience requirement not stated"
    if job.experience_min_years is None:
        return f"Up to {job.experience_max_years:g} years listed; minimum not stated"
    if job.experience_max_years is None:
        return f"Minimum {job.experience_min_years:g} years listed"
    return (
        f"{job.experience_min_years:g}–{job.experience_max_years:g} years listed"
    )


def _requirements_text(description: str | None) -> str:
    """Use a requirements section when present, not generic company boilerplate."""
    if not description:
        return ""
    markers = (
        "requirements",
        "qualifications",
        "what we're looking for",
        "what we are looking for",
        "what you'll bring",
        "what you will bring",
        "skills and experience",
    )
    lowered = description.casefold()
    positions = [lowered.find(marker) for marker in markers if lowered.find(marker) >= 0]
    if not positions:
        return ""
    return description[min(positions):]


def get_candidate_job_matches(
    session: Session,
    candidate_id: UUID,
    *,
    limit: int = 20,
) -> JobMatchReport | None:
    """Rank fresher-suitable active jobs using profile evidence.

    Jobs explicitly requiring more than two years of experience or carrying a
    clearly senior title are excluded. Missing experience/location data is not
    treated as a positive match. Skills are matched against structured job skills
    and an identifiable requirements section, not generic company description.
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
    excluded_jobs: list[JobExclusion] = []
    for job in jobs:
        exclusion_reasons = []
        if _is_senior_title(job.title):
            exclusion_reasons.append("Title indicates a senior or leadership role")
        if _exceeds_fresher_experience(job):
            exclusion_reasons.append(
                f"Minimum experience exceeds {MAX_FRESHER_EXPERIENCE_YEARS} years "
                f"({_experience_reason(job)})"
            )
        if exclusion_reasons:
            excluded_jobs.append(JobExclusion(job=job, reasons=exclusion_reasons))
            continue

        title = job.title.casefold()
        role_hits = [role for role in target_roles if _contains_phrase(title, role)]
        role_score = 40 if role_hits else 0

        job_skill_names = {entry.skill.name.casefold() for entry in job.skills}
        requirements = _requirements_text(job.description_text).casefold()
        searchable_text = f"{title} {requirements}"
        matched_skills = []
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
        reasons.append("Experience: " + _experience_reason(job))
        if role_hits:
            reasons.append("Role matches target role: " + ", ".join(role_hits))
        else:
            reasons.append("Target-role title match not found; score is based on other evidence")
        if matched_skills:
            reasons.append("Matching skills: " + ", ".join(matched_skills))
        if country_match:
            reasons.append(f"Country matches preference: {job.country}")
        elif job.country:
            reasons.append(f"Country does not match saved preferences: {job.country}")
        else:
            reasons.append("Country not stated")
        if mode_match:
            reasons.append(f"Work mode matches preference: {job.work_mode}")
        elif job.work_mode:
            reasons.append(f"Work mode does not match saved preferences: {job.work_mode}")
        else:
            reasons.append("Work mode not stated")
        score = role_score + skill_score + location_score
        if score < MIN_MATCH_SCORE:
            # Low-score active roles remain available in the Discover jobs feed.
            continue
        matches.append(
            JobMatch(
                job=job,
                score=score,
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
    return JobMatchReport(matches=matches[:limit], excluded_jobs=excluded_jobs)
