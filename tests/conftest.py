"""
Shared pytest fixtures for the NBA Four Factors test suite.

Uses an in-memory SQLite database for all tests that need DB access,
ensuring tests are fast, isolated, and never touch the real data file.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.db.base import Base, get_db


@pytest.fixture(scope="function")
def db_engine():
    """
    Create a fresh in-memory SQLite engine for each test function.

    Yields:
        Engine: SQLAlchemy engine backed by in-memory SQLite.
    """
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # Register WAL mode listener (mirrors production setup)
    from sqlalchemy import event

    def _set_pragmas(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    event.listen(engine, "connect", _set_pragmas)

    # Import all models so they're registered before create_all
    import backend.db.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(db_engine):
    """
    Provide a database session connected to the in-memory test database.

    Rolls back all changes after each test to ensure isolation.

    Yields:
        Session: SQLAlchemy session.
    """
    TestingSessionLocal = sessionmaker(bind=db_engine)
    session = TestingSessionLocal()
    yield session
    session.rollback()
    session.close()


@pytest.fixture(scope="function")
def test_client(db_session):
    """
    FastAPI TestClient with the DB dependency overridden to use in-memory DB.

    Yields:
        TestClient: HTTPX-based test client for the FastAPI app.
    """
    from backend.server import app

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def sample_team(db_session):
    """
    Insert a sample team into the test database.

    Returns:
        Team: The persisted team ORM instance.
    """
    from backend.db.models import Team

    team = Team(
        team_id=1610612747,
        abbreviation="LAL",
        full_name="Los Angeles Lakers",
        conference="West",
        division="Pacific",
    )
    db_session.add(team)
    db_session.commit()
    db_session.refresh(team)
    return team


@pytest.fixture
def sample_player(db_session, sample_team):
    """
    Insert a sample player linked to sample_team.

    Returns:
        Player: The persisted player ORM instance.
    """
    from backend.db.models import Player

    player = Player(
        player_id=2544,
        full_name="LeBron James",
        team_id=sample_team.id,
        position="F",
        is_active=True,
    )
    db_session.add(player)
    db_session.commit()
    db_session.refresh(player)
    return player
