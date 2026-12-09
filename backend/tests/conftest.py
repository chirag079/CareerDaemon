"""Shared test fixtures for isolated database tests."""

import pytest

from careerdemon.database.base import Base
from careerdemon.database.session import create_database_engine, get_session_factory


@pytest.fixture
def db_session():
    """Create an isolated in-memory database and close all resources after a test."""
    engine = create_database_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = get_session_factory(engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
