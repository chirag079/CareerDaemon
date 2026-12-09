from careerdemon.db.repositories import JobRepository
from careerdemon.jobs.schemas import JobPosting


def test_content_hash_is_stable_for_whitespace_changes():
    first = JobPosting(
        title="AI Engineer",
        company="Acme",
        source_name="test",
        source_url="https://example.com/job/1",
        description="Build AI systems",
    )
    second = JobPosting(
        title="AI Engineer",
        company="Acme",
        source_name="test",
        source_url="https://example.com/job/1",
        description="  Build   AI systems  ",
    )
    assert JobRepository._content_hash(first) == JobRepository._content_hash(second)


def test_job_values_preserve_source_and_salary_provenance():
    job = JobPosting(
        title="AI Engineer",
        company="Acme",
        source_name="lever",
        source_url="https://example.com/job/1",
    )
    values = JobRepository._values(job)
    assert values["source_name"] == "lever"
    assert values["salary_source"] == "unknown"
    assert values["salary_minimum"] is None
