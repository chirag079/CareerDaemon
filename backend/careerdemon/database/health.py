"""Database connectivity diagnostics."""

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from careerdemon.database.session import get_engine


def check_database_connection() -> tuple[bool, str | None]:
    """Execute a lightweight query without leaking connection details to callers."""
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        return False, exc.__class__.__name__
