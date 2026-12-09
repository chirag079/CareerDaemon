import pytest

from careerdemon.database.session import create_database_engine, get_session_factory

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def test_session_factory_executes_queries_and_closes_cleanly():
    engine = create_database_engine("sqlite:///:memory:")
    session = get_session_factory(engine)()
    try:
        assert session.execute(text("SELECT 1")).scalar_one() == 1
    finally:
        session.close()
        engine.dispose()


def test_sqlite_foreign_key_constraints_are_enabled():
    engine = create_database_engine("sqlite:///:memory:")
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE TABLE parent (id INTEGER PRIMARY KEY)"))
            connection.execute(
                text(
                    "CREATE TABLE child (parent_id INTEGER NOT NULL, "
                    "FOREIGN KEY(parent_id) REFERENCES parent(id))"
                )
            )
            with pytest.raises(IntegrityError):
                connection.execute(text("INSERT INTO child (parent_id) VALUES (99)"))
    finally:
        engine.dispose()
