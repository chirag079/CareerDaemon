from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from careerdemon.config import get_settings


def test_initial_alembic_migration_creates_expected_schema(tmp_path, monkeypatch):
    database_path = tmp_path / "migration_test.sqlite3"
    database_url = f"sqlite:///{database_path}"
    monkeypatch.setenv("DATABASE_URL", database_url)
    get_settings.cache_clear()

    try:
        config = Config("alembic.ini")
        command.upgrade(config, "head")

        engine = create_engine(database_url)
        try:
            table_names = set(inspect(engine).get_table_names())
            assert {
                "alembic_version",
                "candidate_profiles",
                "companies",
                "job_sources",
                "skills",
                "candidate_skills",
                "job_postings",
                "job_skills",
                "applications",
                "application_materials",
                "discovery_sources",
                "recruiter_contacts",
                "application_status_events",
            }.issubset(table_names)
            candidate_columns = {
                column["name"] for column in inspect(engine).get_columns("candidate_profiles")
            }
            assert {"experience", "education", "projects"}.issubset(candidate_columns)
            job_columns = {column["name"] for column in inspect(engine).get_columns("job_postings")}
            assert {
                "verification_status",
                "verification_http_status",
                "verification_note",
                "verification_checked_at",
                "application_url",
            }.issubset(job_columns)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
