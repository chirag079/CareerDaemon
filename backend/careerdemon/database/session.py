"""Database engine and session lifecycle helpers."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from careerdemon.config import Settings, get_settings


def create_database_engine(
    database_url: str,
    *,
    echo: bool = False,
    pool_size: int = 5,
    max_overflow: int = 10,
) -> Engine:
    """Create an engine with safe defaults for PostgreSQL and SQLite tests."""
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            engine = create_engine(
                database_url,
                echo=echo,
                connect_args=connect_args,
                poolclass=StaticPool,
            )
        else:
            engine = create_engine(database_url, echo=echo, connect_args=connect_args)

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(
        database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_recycle=1800,
    )


def get_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a session factory bound to one engine."""
    return sessionmaker(bind=engine, class_=Session, autoflush=False, expire_on_commit=False)


@lru_cache
def get_engine() -> Engine:
    """Return the process-wide application engine."""
    settings: Settings = get_settings()
    return create_database_engine(
        settings.database_url,
        echo=settings.database_echo,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
    )


@lru_cache
def get_application_session_factory() -> sessionmaker[Session]:
    """Return the process-wide application session factory."""
    return get_session_factory(get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that always closes its session after the request."""
    session = get_application_session_factory()()
    try:
        yield session
    finally:
        session.close()
