from datetime import UTC, datetime, timedelta

from careerdemon.jobs.schemas import JobPosting
from careerdemon.matching.assessment import assess_job_fit
from careerdemon.profiles.schemas import CandidateProfile, SkillEvidence, SkillLevel


def test_matching_scores_verified_skills_and_recent_role():
    now = datetime.now(UTC)
    job = JobPosting(
        title="Applied AI Engineer",
        company="Example",
        source_name="test",
        source_url="https://example.com/job",
        country="India",
        work_mode="remote",
        minimum_experience_years=0,
        required_skills=["Python", "FastAPI"],
        posted_at=now - timedelta(days=1),
        is_open=True,
    )
    profile = CandidateProfile(
        target_roles=["Applied AI Engineer", "FDE"],
        experience_years=0,
        skills=[
            SkillEvidence(name="Python", level=SkillLevel.IMPLEMENTED, verified=True),
            SkillEvidence(name="FastAPI", level=SkillLevel.PRACTICAL, verified=True),
        ],
    )
    result = assess_job_fit(job, profile, now=now)
    assert result.eligible is True
    assert result.role_score == 100
    assert result.skills_score == 100
    assert result.missing_skills == []


def test_learning_skill_does_not_count_as_verified_match():
    job = JobPosting(
        title="GenAI Engineer",
        company="Example",
        source_name="test",
        source_url="https://example.com/job",
        required_skills=["LangGraph"],
    )
    profile = CandidateProfile(
        skills=[
            SkillEvidence(name="LangGraph", level=SkillLevel.LEARNING, verified=True)
        ]
    )
    result = assess_job_fit(job, profile)
    assert result.skills_score == 0
    assert result.missing_skills == ["LangGraph"]


def test_international_onsite_role_is_ineligible_for_remote_only_profile():
    job = JobPosting(
        title="AI Engineer",
        company="Example",
        source_name="test",
        source_url="https://example.com/job",
        country="United States",
        work_mode="onsite",
    )
    result = assess_job_fit(job, CandidateProfile(remote_only_outside_india=True))
    assert result.eligible is False
    assert result.location_score == 0
