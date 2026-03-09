"""
Pydantic request/response schemas for all API endpoints.

These define the public contract between the frontend and backend.
Business logic belongs in the factors/, assessment/, and chat/ modules.
"""

from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, field_validator


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------


class TeamSchema(BaseModel):
    """Basic team information."""

    id: int
    team_id: int
    abbreviation: str
    full_name: str
    conference: Optional[str] = None
    division: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Games
# ---------------------------------------------------------------------------


class GameSummary(BaseModel):
    """Compact game summary for the games list view."""

    game_id: str
    game_date: date
    home_team: TeamSchema
    away_team: TeamSchema
    status: str  # "scheduled" | "in_progress" | "final"
    home_score: Optional[int] = None
    away_score: Optional[int] = None
    season: str
    predicted_winner: Optional[str] = None
    win_probability_home: Optional[float] = None

    model_config = {"from_attributes": True}


class GameRefreshRequest(BaseModel):
    """Request body for triggering a game schedule refresh."""

    date_from: str  # "MM/DD/YYYY"
    date_to: str  # "MM/DD/YYYY"
    season: Optional[str] = None


# ---------------------------------------------------------------------------
# Four Factors
# ---------------------------------------------------------------------------


class FourFactorsSchema(BaseModel):
    """Container for the four individual factor values."""

    efg_pct: Optional[float] = None
    tov_pct: Optional[float] = None
    orb_pct: Optional[float] = None
    ftr: Optional[float] = None
    composite: Optional[float] = None


class FactorWeightsSchema(BaseModel):
    """Factor weights — must sum to 1.0 (validated)."""

    efg: float = 0.40
    tov: float = 0.25
    orb: float = 0.20
    ftr: float = 0.15

    @field_validator("ftr")
    @classmethod
    def weights_must_sum_to_one(cls, ftr: float, info) -> float:
        """Validate that all four weights sum to 1.0."""
        data = info.data
        total = data.get("efg", 0) + data.get("tov", 0) + data.get("orb", 0) + ftr
        if abs(total - 1.0) > 0.001:
            raise ValueError(
                f"Weights must sum to 1.0 (got {total:.4f}). "
                f"Adjust efg={data.get('efg')}, tov={data.get('tov')}, "
                f"orb={data.get('orb')}, ftr={ftr}."
            )
        return ftr


# ---------------------------------------------------------------------------
# Players & Availability
# ---------------------------------------------------------------------------


class PlayerFactorsSchema(BaseModel):
    """Player-level Four Factors and metadata for the roster view."""

    player_id: int
    player_db_id: int
    full_name: str
    position: Optional[str] = None
    is_available: bool
    override_minutes: Optional[float] = None
    expected_minutes: Optional[float] = None
    factors: Optional[FourFactorsSchema] = None
    games_used: Optional[int] = None


class PlayerAvailabilityUpdate(BaseModel):
    """Request body for updating player availability."""

    is_available: bool
    override_minutes: Optional[float] = None
    source: str = "manual"  # "manual" | "auto"

    @field_validator("source")
    @classmethod
    def source_must_be_valid(cls, v: str) -> str:
        """Restrict source to known values."""
        if v not in ("manual", "auto"):
            raise ValueError("source must be 'manual' or 'auto'")
        return v


class RosterResponse(BaseModel):
    """Both team rosters for a game with availability and factor data."""

    game_id: str
    home_team: TeamSchema
    away_team: TeamSchema
    home_players: list[PlayerFactorsSchema]
    away_players: list[PlayerFactorsSchema]
    rolling_n: int


# ---------------------------------------------------------------------------
# Predictions
# ---------------------------------------------------------------------------


class TeamPredictionSchema(BaseModel):
    """Predicted Four Factors for one team."""

    factors: FourFactorsSchema
    raw_factors: FourFactorsSchema
    composite: Optional[float] = None
    players_included: int
    total_expected_minutes: float
    minutes_coverage_pct: float
    used_fallback: bool = False


class GamePredictionResponse(BaseModel):
    """Full prediction response for a game."""

    game_id: str
    game_date: date
    home_team: TeamSchema
    away_team: TeamSchema
    game_status: str
    home: TeamPredictionSchema
    away: TeamPredictionSchema
    win_probability_home: float
    predicted_winner: str
    weights: FactorWeightsSchema
    rolling_n: int
    predicted_at: datetime
    staleness_warning: bool = False  # True if prediction is > 4 hours old


class ActualsResponse(BaseModel):
    """Actual Four Factors for a completed game."""

    game_id: str
    home: FourFactorsSchema
    away: FourFactorsSchema
    actual_winner: Optional[str] = None
    computed_at: datetime


# ---------------------------------------------------------------------------
# Assessment
# ---------------------------------------------------------------------------


class FactorErrorMetrics(BaseModel):
    """Per-factor error statistics."""

    mae: float  # Mean Absolute Error
    rmse: float  # Root Mean Squared Error
    bias: float  # Mean signed error (positive = over-predicted)


class CalibrationBin(BaseModel):
    """One bin in the win probability calibration chart."""

    bin_low: float  # Lower bound of win probability bin
    bin_high: float  # Upper bound of win probability bin
    predicted_rate: float  # Mean predicted probability in this bin
    actual_rate: float  # Fraction of games home team actually won
    count: int  # Number of games in this bin


class AssessmentMetricsResponse(BaseModel):
    """Full assessment metrics response."""

    games_evaluated: int
    date_range_start: date
    date_range_end: date
    rolling_n: int
    win_accuracy: float
    brier_score: float
    log_loss: float
    per_factor: dict[str, FactorErrorMetrics]  # keys: efg_pct, tov_pct, orb_pct, ftr
    composite_pearson_r: Optional[float] = None
    calibration: list[CalibrationBin]


class ResidualPoint(BaseModel):
    """Single game data point for the residual scatter chart."""

    game_id: str
    game_date: date
    home_team_abbr: str
    away_team_abbr: str
    predicted_composite_diff: float
    actual_point_diff: int  # home - away
    predicted_winner: str
    actual_winner: str
    correct: bool


class WeightsUpdateRequest(BaseModel):
    """Request body for updating global factor weights."""

    weights: FactorWeightsSchema


class OptimizeWeightsResponse(BaseModel):
    """Result of the grid-search weight optimization."""

    optimal_weights: FactorWeightsSchema
    best_brier_score: float
    iterations_evaluated: int


# ---------------------------------------------------------------------------
# Chat
# ---------------------------------------------------------------------------


class ChatMessageRequest(BaseModel):
    """Request body for the non-streaming chat endpoint."""

    message: str
    game_id: Optional[str] = None  # Optional game context


class ChatMessageResponse(BaseModel):
    """Response from the non-streaming chat endpoint."""

    response: str
    model: str
    context_used: bool  # Whether game-specific context was injected


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------


class ConfigResponse(BaseModel):
    """All current configuration values."""

    rolling_n: int
    weight_efg: float
    weight_tov: float
    weight_orb: float
    weight_ftr: float
    logistic_k: float
    home_advantage: float
    def_blend_ratio: float
    ollama_model: str
    nba_season: str


class ConfigUpdateRequest(BaseModel):
    """Partial config update — any field can be omitted."""

    rolling_n: Optional[int] = None
    weight_efg: Optional[float] = None
    weight_tov: Optional[float] = None
    weight_orb: Optional[float] = None
    weight_ftr: Optional[float] = None
    logistic_k: Optional[float] = None
    home_advantage: Optional[float] = None
    def_blend_ratio: Optional[float] = None
    ollama_model: Optional[str] = None
