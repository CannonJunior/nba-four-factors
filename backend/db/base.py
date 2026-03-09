"""
SQLAlchemy engine, session factory, and declarative base.

WAL mode is enabled at connection time for better SQLite concurrency
when APScheduler background jobs run alongside FastAPI request handlers.
"""

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config import settings


def _set_wal_mode(dbapi_connection, connection_record):
    """
    Enable WAL journaling mode for better concurrent read/write performance.

    Args:
        dbapi_connection: The raw DBAPI connection.
        connection_record: The connection pool record (unused).
    """
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def create_db_engine(database_url: str | None = None):
    """
    Create a SQLAlchemy engine configured for SQLite with WAL mode.

    Args:
        database_url: Override the URL from settings (useful for testing).

    Returns:
        sqlalchemy.Engine: Configured engine.
    """
    url = database_url or settings.database_url
    is_sqlite = url.startswith("sqlite")

    kwargs = {}
    if is_sqlite:
        # StaticPool ensures the same connection is reused across threads,
        # preventing "database is locked" errors with SQLite.
        if url == "sqlite:///:memory:":
            kwargs["connect_args"] = {"check_same_thread": False}
            kwargs["poolclass"] = StaticPool
        else:
            kwargs["connect_args"] = {"check_same_thread": False}

    engine = create_engine(url, **kwargs)

    if is_sqlite:
        event.listen(engine, "connect", _set_wal_mode)

    return engine


# Default engine used by the application
engine = create_db_engine()

# Session factory
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""
    pass


def get_db():
    """
    FastAPI dependency that provides a database session.

    Yields:
        Session: SQLAlchemy session, closed after request completes.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
