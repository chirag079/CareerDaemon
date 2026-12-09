from careerdemon.db import models  # noqa: F401
from careerdemon.db.base import Base


def test_core_tables_are_registered():
    expected = {
        "jobs",
        "candidate_profiles",
        "job_matches",
        "resume_versions",
        "applications",
        "recruiter_contacts",
        "outreach",
        "agent_runs",
    }
    assert expected.issubset(set(Base.metadata.tables))


def test_applications_enforce_one_application_per_job():
    table = Base.metadata.tables["applications"]
    unique_columns = {
        column.name
        for constraint in table.constraints
        if constraint.__class__.__name__ == "UniqueConstraint"
        for column in constraint.columns
    }
    assert "job_id" in unique_columns
