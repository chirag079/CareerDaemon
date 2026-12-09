import pytest

from careerdemon.database.models import CandidateProfile, JobPosting
from careerdemon.repositories.applications import ApplicationRepository
from careerdemon.repositories.candidates import CandidateRepository
from careerdemon.repositories.jobs import JobPostingRepository


def test_candidate_repository_creates_and_fetches_by_email(db_session):
    candidate = CandidateRepository.create(
        db_session,
        CandidateProfile(full_name="Repository Candidate", email="repo@example.com"),
    )
    assert CandidateRepository.get_by_id(db_session, candidate.id) is candidate
    assert CandidateRepository.get_by_email(db_session, "repo@example.com") is candidate


def test_job_repository_filters_active_jobs(db_session):
    db_session.add_all(
        [
            JobPosting(
                title="Remote Python Engineer",
                canonical_url="https://example.com/jobs/remote-python",
                country="India",
                work_mode="remote",
            ),
            JobPosting(
                title="Onsite Backend Engineer",
                canonical_url="https://example.com/jobs/onsite-backend",
                country="India",
                work_mode="onsite",
            ),
            JobPosting(
                title="Closed Python Engineer",
                canonical_url="https://example.com/jobs/closed-python",
                country="India",
                work_mode="remote",
                status="closed",
            ),
        ]
    )
    db_session.commit()

    results = JobPostingRepository.list_active(
        db_session, country="India", work_mode="remote"
    )
    assert len(results) == 1
    assert results[0].title == "Remote Python Engineer"
    assert JobPostingRepository.get_by_canonical_url(
        db_session, "https://example.com/jobs/remote-python"
    ) is results[0]


def test_job_repository_validates_pagination(db_session):
    with pytest.raises(ValueError):
        JobPostingRepository.list_active(db_session, limit=101)
    with pytest.raises(ValueError):
        JobPostingRepository.list_active(db_session, offset=-1)


def test_application_repository_is_idempotent(db_session):
    candidate = CandidateProfile(full_name="Idempotent Candidate")
    job = JobPosting(
        title="Applied AI Engineer",
        canonical_url="https://example.com/jobs/applied-ai",
    )
    db_session.add_all([candidate, job])
    db_session.commit()

    first, created_first = ApplicationRepository.create_if_missing(
        db_session,
        candidate_id=candidate.id,
        job_id=job.id,
    )
    second, created_second = ApplicationRepository.create_if_missing(
        db_session,
        candidate_id=candidate.id,
        job_id=job.id,
    )

    assert created_first is True
    assert created_second is False
    assert first.id == second.id
    assert ApplicationRepository.get_for_candidate_and_job(
        db_session, candidate.id, job.id
    ) is first
