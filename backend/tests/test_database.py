from uuid import UUID

import pytest

from careerdemon.database.base import Base
from careerdemon.database.models import (
    Application,
    CandidateProfile,
    CandidateSkill,
    Company,
    JobPosting,
    JobSource,
    JobSkill,
    Skill,
)
from careerdemon.database.session import create_database_engine, get_session_factory

from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def db_session():
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = get_session_factory(engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_all_expected_tables_are_registered():
    engine = create_database_engine("sqlite:///:memory:")
    try:
        Base.metadata.create_all(engine)
        table_names = set(inspect(engine).get_table_names())
        assert {
            "candidate_profiles",
            "companies",
            "job_sources",
            "skills",
            "candidate_skills",
            "job_postings",
            "job_skills",
            "applications",
        }.issubset(table_names)
    finally:
        engine.dispose()


def test_candidate_job_and_application_relationships(db_session):
    candidate = CandidateProfile(
        full_name="Test Candidate",
        email="candidate@example.com",
        target_roles=["Applied AI Engineer"],
        preferred_countries=["India"],
        preferred_work_modes=["remote", "hybrid"],
    )
    company = Company(name="Example Labs", normalized_name="example labs")
    source = JobSource(
        name="Example ATS", source_type="ats", base_url="https://jobs.example.com"
    )
    skill = Skill(name="Python", normalized_name="python")
    job = JobPosting(
        title="Junior Applied AI Engineer",
        canonical_url="https://jobs.example.com/roles/123",
        country="India",
        work_mode="remote",
        company=company,
        source=source,
        skills=[JobSkill(skill=skill, is_required=True)],
    )
    candidate.skills.append(
        CandidateSkill(skill=skill, proficiency_level="intermediate", years_experience=1.0)
    )
    application = Application(candidate=candidate, job=job, status="saved")

    db_session.add_all([candidate, company, source, skill, job, application])
    db_session.commit()

    assert application.id is not None
    assert job.company.name == "Example Labs"
    assert candidate.skills[0].skill.normalized_name == "python"
    assert job.skills[0].skill.name == "Python"
    assert candidate.applications[0].job.title == "Junior Applied AI Engineer"


def test_duplicate_candidate_job_application_is_rejected(db_session):
    candidate = CandidateProfile(full_name="Test Candidate")
    job = JobPosting(
        title="Python Engineer", canonical_url="https://example.com/jobs/python-engineer"
    )
    db_session.add_all([candidate, job])
    db_session.flush()
    db_session.add_all(
        [
            Application(candidate=candidate, job=job),
            Application(candidate=candidate, job=job),
        ]
    )

    with pytest.raises(IntegrityError):
        db_session.commit()


def test_duplicate_canonical_job_url_is_rejected(db_session):
    db_session.add_all(
        [
            JobPosting(title="Role A", canonical_url="https://example.com/jobs/1"),
            JobPosting(title="Role B", canonical_url="https://example.com/jobs/1"),
        ]
    )
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_candidate_skill_association_uses_composite_key(db_session):
    candidate = CandidateProfile(full_name="Test Candidate")
    skill = Skill(name="FastAPI", normalized_name="fastapi")
    db_session.add_all([candidate, skill])
    db_session.flush()
    db_session.add(
        CandidateSkill(candidate_profile_id=candidate.id, skill_id=skill.id)
    )
    db_session.commit()
    assert isinstance(candidate.id, UUID)
