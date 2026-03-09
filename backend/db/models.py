"""
SQLAlchemy ORM models for the NBA Four Factors application.

All 11 tables are defined here. Business logic stays in the factors/,
assessment/, and ingestion/ modules — models are data containers only.
"""

from datetime import datetime
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.db.base import Base


class Team(Base):
    """NBA team reference data."""

    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, unique=True, nullable=False, index=True)  # nba_api ID
    abbreviation = Column(String(10), nullable=False)
    full_name = Column(String(100), nullable=False)
    conference = Column(String(20))
    division = Column(String(50))

    players = relationship("Player", back_populates="team")
    home_games = relationship(
        "Game", foreign_keys="Game.home_team_id", back_populates="home_team"
    )
    away_games = relationship(
        "Game", foreign_keys="Game.away_team_id", back_populates="away_team"
    )


class Player(Base):
    """NBA player reference data."""

    __tablename__ = "players"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, unique=True, nullable=False, index=True)  # nba_api ID
    full_name = Column(String(100), nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)
    position = Column(String(20))
    is_active = Column(Boolean, default=True, nullable=False)

    team = relationship("Team", back_populates="players")
    game_logs = relationship("PlayerGameLog", back_populates="player")
    availability = relationship("PlayerAvailability", back_populates="player")
    factor_cache = relationship("PlayerFactorCache", back_populates="player")
    injury_reports = relationship("InjuryReport", back_populates="player")


class Game(Base):
    """NBA game schedule and results."""

    __tablename__ = "games"

    id = Column(Integer, primary_key=True)
    game_id = Column(String(20), unique=True, nullable=False, index=True)  # nba_api ID
    game_date = Column(Date, nullable=False, index=True)
    home_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    away_team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    # Possible values: "scheduled" | "in_progress" | "final"
    status = Column(String(20), nullable=False, default="scheduled")
    home_score = Column(Integer)
    away_score = Column(Integer)
    season = Column(String(10), nullable=False, default="2025-26")
    fetched_at = Column(DateTime)

    home_team = relationship("Team", foreign_keys=[home_team_id], back_populates="home_games")
    away_team = relationship("Team", foreign_keys=[away_team_id], back_populates="away_games")
    prediction = relationship("GamePrediction", back_populates="game", uselist=False)
    actuals = relationship("GameActuals", back_populates="game", uselist=False)

    __table_args__ = (
        Index("ix_games_date_status", "game_date", "status"),
    )


class PlayerGameLog(Base):
    """Per-player per-game box score statistics."""

    __tablename__ = "player_game_logs"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    game_id = Column(String(20), nullable=False)
    game_date = Column(Date, nullable=False)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)
    minutes_played = Column(Float)
    fgm = Column(Integer, default=0)
    fga = Column(Integer, default=0)
    fg3m = Column(Integer, default=0)
    fg3a = Column(Integer, default=0)
    ftm = Column(Integer, default=0)
    fta = Column(Integer, default=0)
    oreb = Column(Integer, default=0)
    dreb = Column(Integer, default=0)
    reb = Column(Integer, default=0)
    tov = Column(Integer, default=0)
    pts = Column(Integer, default=0)
    plus_minus = Column(Integer)
    fetched_at = Column(DateTime)

    player = relationship("Player", back_populates="game_logs")

    __table_args__ = (
        UniqueConstraint("player_id", "game_id", name="uq_player_game"),
        # Critical for rolling window queries: player + date descending
        Index("ix_player_game_logs_player_date", "player_id", "game_date"),
    )


class TeamGameStats(Base):
    """Team-level box score totals per game (offensive + defensive)."""

    __tablename__ = "team_game_stats"

    id = Column(Integer, primary_key=True)
    team_id = Column(Integer, ForeignKey("teams.id"), nullable=False)
    game_id = Column(String(20), nullable=False)
    game_date = Column(Date, nullable=False)
    is_home = Column(Boolean, nullable=False)
    opp_team_id = Column(Integer, ForeignKey("teams.id"), nullable=True)

    # Offensive totals
    fgm = Column(Integer, default=0)
    fga = Column(Integer, default=0)
    fg3m = Column(Integer, default=0)
    fg3a = Column(Integer, default=0)
    ftm = Column(Integer, default=0)
    fta = Column(Integer, default=0)
    oreb = Column(Integer, default=0)
    dreb = Column(Integer, default=0)
    tov = Column(Integer, default=0)
    pts = Column(Integer, default=0)

    # Defensive totals (opponent stats in this game)
    opp_fgm = Column(Integer, default=0)
    opp_fga = Column(Integer, default=0)
    opp_fg3m = Column(Integer, default=0)
    opp_fg3a = Column(Integer, default=0)
    opp_ftm = Column(Integer, default=0)
    opp_fta = Column(Integer, default=0)
    opp_oreb = Column(Integer, default=0)
    opp_dreb = Column(Integer, default=0)
    opp_tov = Column(Integer, default=0)
    opp_pts = Column(Integer, default=0)

    fetched_at = Column(DateTime)

    __table_args__ = (
        UniqueConstraint("team_id", "game_id", name="uq_team_game"),
        Index("ix_team_game_stats_team_date", "team_id", "game_date"),
    )


class PlayerAvailability(Base):
    """
    Player availability for a specific game.

    source="auto" rows are overwritten by injury feed refresh.
    source="manual" rows are NEVER overwritten automatically.
    """

    __tablename__ = "player_availability"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    game_id = Column(String(20), nullable=False)
    is_available = Column(Boolean, default=True, nullable=False)
    # NULL means "use rolling average"; a value overrides expected minutes
    override_minutes = Column(Float, nullable=True)
    source = Column(String(10), default="auto", nullable=False)  # "auto" | "manual"
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    player = relationship("Player", back_populates="availability")

    __table_args__ = (
        UniqueConstraint("player_id", "game_id", name="uq_player_availability"),
        Index("ix_player_availability_game", "game_id"),
    )


class InjuryReport(Base):
    """Historical injury status records fetched from NBA API."""

    __tablename__ = "injury_reports"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    report_date = Column(Date, nullable=False)
    # "OUT" | "DOUBTFUL" | "QUESTIONABLE" | "AVAILABLE" | "GTD"
    status = Column(String(20), nullable=False)
    reason = Column(Text)
    source = Column(String(20), default="nba_api")
    fetched_at = Column(DateTime, default=datetime.utcnow)

    player = relationship("Player", back_populates="injury_reports")

    __table_args__ = (
        Index("ix_injury_reports_player_date", "player_id", "report_date"),
    )


class PlayerFactorCache(Base):
    """
    Cached rolling Four Factors per player per date.

    Keyed by (player_id, as_of_date, rolling_n) so different rolling windows
    can coexist without invalidating each other.
    """

    __tablename__ = "player_factor_cache"

    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), nullable=False)
    as_of_date = Column(Date, nullable=False)
    rolling_n = Column(Integer, nullable=False)
    efg_pct = Column(Float)
    tov_pct = Column(Float)
    orb_pct = Column(Float)
    ftr = Column(Float)
    avg_minutes = Column(Float)
    games_used = Column(Integer, default=0)
    computed_at = Column(DateTime, default=datetime.utcnow)

    player = relationship("Player", back_populates="factor_cache")

    __table_args__ = (
        UniqueConstraint(
            "player_id", "as_of_date", "rolling_n", name="uq_player_factor_cache"
        ),
    )


class GamePrediction(Base):
    """
    Stored Four Factors prediction for a game.

    Includes the weights used at prediction time so assessment comparisons
    are valid even if global weights are later changed.
    """

    __tablename__ = "game_predictions"

    id = Column(Integer, primary_key=True)
    game_id = Column(String(20), ForeignKey("games.game_id"), unique=True, nullable=False)
    predicted_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    rolling_n = Column(Integer, nullable=False)

    # Home team predicted factors
    home_efg_pct = Column(Float)
    home_tov_pct = Column(Float)
    home_orb_pct = Column(Float)
    home_ftr = Column(Float)
    home_composite = Column(Float)

    # Away team predicted factors
    away_efg_pct = Column(Float)
    away_tov_pct = Column(Float)
    away_orb_pct = Column(Float)
    away_ftr = Column(Float)
    away_composite = Column(Float)

    # Weights used at prediction time
    weight_efg = Column(Float, nullable=False, default=0.40)
    weight_tov = Column(Float, nullable=False, default=0.25)
    weight_orb = Column(Float, nullable=False, default=0.20)
    weight_ftr = Column(Float, nullable=False, default=0.15)

    win_probability_home = Column(Float)
    predicted_winner = Column(String(10))  # "home" | "away"

    game = relationship("Game", back_populates="prediction")


class GameActuals(Base):
    """Actual Four Factors computed from completed game box scores."""

    __tablename__ = "game_actuals"

    id = Column(Integer, primary_key=True)
    game_id = Column(String(20), ForeignKey("games.game_id"), unique=True, nullable=False)

    # Home team actual factors
    home_efg_pct = Column(Float)
    home_tov_pct = Column(Float)
    home_orb_pct = Column(Float)
    home_ftr = Column(Float)
    home_composite = Column(Float)

    # Away team actual factors
    away_efg_pct = Column(Float)
    away_tov_pct = Column(Float)
    away_orb_pct = Column(Float)
    away_ftr = Column(Float)
    away_composite = Column(Float)

    actual_winner = Column(String(10))  # "home" | "away"
    computed_at = Column(DateTime, default=datetime.utcnow)

    game = relationship("Game", back_populates="actuals")


class Config(Base):
    """
    Key-value configuration store.

    Stores tunable parameters that can be adjusted via the Assessment tab
    without requiring a restart or code change.
    """

    __tablename__ = "config"

    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
