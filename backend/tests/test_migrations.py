import pytest
from alembic import command
from alembic.config import Config
from careerdemon.config import get_settings
from sqlalchemy import create_engine, inspect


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
            }.issubset(table_names)
        finally:
            engine.dispose()
    finally:
        get_settings.cache_clear()
