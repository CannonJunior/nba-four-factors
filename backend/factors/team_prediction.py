"""
Team-level Four Factors prediction engine.

Combines player-level rolling factors (weighted by expected minutes) with
defensive adjustments based on opponent tendencies to produce pre-game
team-level Four Factors predictions.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.db.models import (
    Game,
    GamePrediction,
    Player,
    PlayerAvailability,
)
from backend.factors.formulas import (
    FourFactors,
    FactorWeights,
    apply_defensive_adjustment,
    composite_score,
    weighted_average_factors,
    win_probability,
)
from backend.factors.player_factors import (
    compute_player_rolling_factors,
    get_player_rolling_minutes,
)

logger = logging.getLogger(__name__)


@dataclass
class TeamPredictionResult:
    """
    Result of predicting Four Factors for one team in a game.

    Args:
        factors: Predicted Four Factors (with defensive adjustment).
        raw_factors: Unadjusted player-weighted factors.
        composite: Composite score using current weights.
        players_included: Number of players with valid factor data.
        total_expected_minutes: Sum of expected minutes for included players.
        minutes_coverage_pct: Fraction of 240 possible team-minutes covered.
        used_fallback: True if team season aggregates were used as fallback.
    """

    factors: FourFactors
    raw_factors: FourFactors
    composite: Optional[float]
    players_included: int
    total_expected_minutes: float
    minutes_coverage_pct: float
    used_fallback: bool = False


@dataclass
class GamePredictionResult:
    """Combined prediction for both teams in a game."""

    game_id: str
    home: TeamPredictionResult
    away: TeamPredictionResult
    win_probability_home: float
    predicted_winner: str  # "home" | "away"
    weights: FactorWeights
    rolling_n: int
    predicted_at: datetime


def predict_team_factors(
    db: Session,
    game: Game,
    team_id: int,
    opponent_team_id: int,
    as_of_date: date,
    rolling_n: int = 10,
    weights: Optional[FactorWeights] = None,
    def_blend_ratio: float = 0.50,
) -> TeamPredictionResult:
    """
    Predict Four Factors for a team in a specific game.

    Steps:
    1. Load available players for this team/game.
    2. For each player, get expected minutes (override or rolling avg).
    3. Compute weighted average Four Factors across available players.
    4. Apply defensive adjustment based on opponent's defensive stats.
    5. Fallback to team season aggregates if player data is insufficient.

    Args:
        db: Active database session.
        game: Game ORM object.
        team_id: Internal DB PK of the team to predict for.
        opponent_team_id: Internal DB PK of the opposing team.
        as_of_date: Prediction date (use stats before this date).
        rolling_n: Rolling window size for player factors.
        weights: Factor weights (defaults to standard 40/25/20/15).
        def_blend_ratio: Weight of defensive adjustment (0=none, 1=full).

    Returns:
        TeamPredictionResult: Prediction with quality indicators.
    """
    if weights is None:
        weights = FactorWeights()

    availability_rows = (
        db.query(PlayerAvailability)
        .join(Player, Player.id == PlayerAvailability.player_id)
        .filter(
            PlayerAvailability.game_id == game.game_id,
            PlayerAvailability.is_available == True,  # noqa: E712
            Player.team_id == team_id,
        )
        .all()
    )

    player_factor_pairs: list[tuple[FourFactors, float]] = []

    for avail in availability_rows:
        player = avail.player

        # Expected minutes: manual override → rolling average
        if avail.override_minutes is not None:
            expected_minutes = avail.override_minutes
        else:
            avg_min = get_player_rolling_minutes(
                db, player.id, as_of_date, rolling_n
            )
            if avg_min is None or avg_min == 0:
                logger.debug(
                    "No minutes data for player %s (%d); skipping.",
                    player.full_name,
                    player.id,
                )
                continue
            expected_minutes = avg_min

        factors = compute_player_rolling_factors(
            db, player.id, as_of_date, rolling_n
        )
        if factors is None:
            logger.debug(
                "Insufficient factor data for player %s; skipping.",
                player.full_name,
            )
            continue

        player_factor_pairs.append((factors, expected_minutes))

    total_expected_minutes = sum(m for _, m in player_factor_pairs)
    players_included = len(player_factor_pairs)
    used_fallback = False

    if total_expected_minutes == 0 or players_included == 0:
        # Fallback: use team season aggregates
        logger.warning(
            "No player data for team %d in game %s; using team aggregates.",
            team_id,
            game.game_id,
        )
        raw_factors = _get_team_season_factors(db, team_id)
        used_fallback = True
        total_expected_minutes = 240.0
    else:
        raw_factors = weighted_average_factors(player_factor_pairs)

    # Apply defensive adjustment
    opp_def = _get_opponent_defensive_factors(db, opponent_team_id)
    league_avg = _get_league_average_defensive_factors(db)

    adjusted_factors = apply_defensive_adjustment(
        raw_factors,
        opp_def_efg=opp_def.get("efg_allowed") if opp_def else None,
        opp_def_tov=opp_def.get("tov_forced") if opp_def else None,
        opp_def_orb=opp_def.get("orb_denied") if opp_def else None,
        opp_def_ftr=opp_def.get("ftr_allowed") if opp_def else None,
        league_avg_efg=league_avg.get("efg_allowed") if league_avg else None,
        league_avg_tov=league_avg.get("tov_forced") if league_avg else None,
        league_avg_orb=league_avg.get("orb_denied") if league_avg else None,
        league_avg_ftr=league_avg.get("ftr_allowed") if league_avg else None,
        blend_ratio=def_blend_ratio,
    )

    comp = composite_score(adjusted_factors, weights)
    minutes_coverage = min(total_expected_minutes / 240.0, 1.0)

    return TeamPredictionResult(
        factors=adjusted_factors,
        raw_factors=raw_factors,
        composite=comp,
        players_included=players_included,
        total_expected_minutes=total_expected_minutes,
        minutes_coverage_pct=minutes_coverage,
        used_fallback=used_fallback,
    )


def predict_game(
    db: Session,
    game: Game,
    rolling_n: int = 10,
    weights: Optional[FactorWeights] = None,
    logistic_k: float = 10.0,
    home_advantage: float = 0.02,
    def_blend_ratio: float = 0.50,
    store_result: bool = True,
) -> GamePredictionResult:
    """
    Generate a complete game prediction for both teams.

    Args:
        db: Active database session.
        game: Game ORM object.
        rolling_n: Rolling window for player factor computation.
        weights: Factor weights (defaults to standard 40/25/20/15).
        logistic_k: Logistic curve steepness for win probability.
        home_advantage: Home court composite score advantage.
        def_blend_ratio: Defensive adjustment blend ratio.
        store_result: Whether to persist the result in game_predictions.

    Returns:
        GamePredictionResult: Full prediction for the game.
    """
    if weights is None:
        weights = FactorWeights()

    as_of_date = game.game_date

    home_pred = predict_team_factors(
        db,
        game,
        team_id=game.home_team_id,
        opponent_team_id=game.away_team_id,
        as_of_date=as_of_date,
        rolling_n=rolling_n,
        weights=weights,
        def_blend_ratio=def_blend_ratio,
    )

    away_pred = predict_team_factors(
        db,
        game,
        team_id=game.away_team_id,
        opponent_team_id=game.home_team_id,
        as_of_date=as_of_date,
        rolling_n=rolling_n,
        weights=weights,
        def_blend_ratio=def_blend_ratio,
    )

    # Compute win probability; handle None composites gracefully
    home_comp = home_pred.composite or 0.0
    away_comp = away_pred.composite or 0.0
    wp_home = win_probability(home_comp, away_comp, logistic_k, home_advantage)
    predicted_winner = "home" if wp_home >= 0.5 else "away"

    predicted_at = datetime.utcnow()
    result = GamePredictionResult(
        game_id=game.game_id,
        home=home_pred,
        away=away_pred,
        win_probability_home=wp_home,
        predicted_winner=predicted_winner,
        weights=weights,
        rolling_n=rolling_n,
        predicted_at=predicted_at,
    )

    if store_result:
        _store_prediction(db, result, game.game_id)

    return result


def _store_prediction(db: Session, result: GamePredictionResult, game_id: str) -> None:
    """
    Upsert a GamePredictionResult into the game_predictions table.

    Args:
        db: Active database session.
        result: The computed prediction to store.
        game_id: The game's nba_api ID.
    """
    existing = db.query(GamePrediction).filter_by(game_id=game_id).first()
    data = {
        "predicted_at": result.predicted_at,
        "rolling_n": result.rolling_n,
        "home_efg_pct": result.home.factors.efg_pct,
        "home_tov_pct": result.home.factors.tov_pct,
        "home_orb_pct": result.home.factors.orb_pct,
        "home_ftr": result.home.factors.ftr,
        "home_composite": result.home.composite,
        "away_efg_pct": result.away.factors.efg_pct,
        "away_tov_pct": result.away.factors.tov_pct,
        "away_orb_pct": result.away.factors.orb_pct,
        "away_ftr": result.away.factors.ftr,
        "away_composite": result.away.composite,
        "weight_efg": result.weights.efg,
        "weight_tov": result.weights.tov,
        "weight_orb": result.weights.orb,
        "weight_ftr": result.weights.ftr,
        "win_probability_home": result.win_probability_home,
        "predicted_winner": result.predicted_winner,
    }
    if existing:
        for k, v in data.items():
            setattr(existing, k, v)
    else:
        db.add(GamePrediction(game_id=game_id, **data))
    db.commit()


def _get_team_season_factors(db: Session, team_id: int) -> FourFactors:
    """
    Compute team-level season-aggregate Four Factors as a fallback.

    Sums all non-sentinel game rows for the team and computes factors.

    Args:
        db: Active database session.
        team_id: Internal team PK.

    Returns:
        FourFactors: Season-aggregate factors, or all-None if no data.
    """
    from backend.db.models import TeamGameStats
    from backend.factors.formulas import efg_pct, tov_pct, orb_pct, free_throw_rate

    rows = (
        db.query(TeamGameStats)
        .filter(
            TeamGameStats.team_id == team_id,
            ~TeamGameStats.game_id.like("SEASON_%"),
        )
        .all()
    )

    if not rows:
        return FourFactors(efg_pct=None, tov_pct=None, orb_pct=None, ftr=None)

    total_fgm = sum(r.fgm for r in rows)
    total_fg3m = sum(r.fg3m for r in rows)
    total_fga = sum(r.fga for r in rows)
    total_fta = sum(r.fta for r in rows)
    total_oreb = sum(r.oreb for r in rows)
    total_tov = sum(r.tov for r in rows)
    total_opp_dreb = sum(r.opp_dreb for r in rows)

    return FourFactors(
        efg_pct=efg_pct(total_fgm, total_fg3m, total_fga),
        tov_pct=tov_pct(total_tov, total_fga, total_fta),
        orb_pct=orb_pct(total_oreb, total_opp_dreb),
        ftr=free_throw_rate(total_fta, total_fga),
    )


def _get_opponent_defensive_factors(db: Session, team_id: int) -> Optional[dict]:
    """
    Get opponent's defensive Four Factors from stored season aggregate.

    Args:
        db: Active database session.
        team_id: Internal team PK (the defending team).

    Returns:
        dict | None: Keys efg_allowed, tov_forced, orb_denied, ftr_allowed.
    """
    from backend.ingestion.team_ingestion import get_team_defensive_four_factors

    return get_team_defensive_four_factors(db, team_id)


def _get_league_average_defensive_factors(db: Session) -> Optional[dict]:
    """
    Compute league-average defensive Four Factors across all teams.

    Args:
        db: Active database session.

    Returns:
        dict | None: League average defensive factors, or None if no data.
    """
    from backend.db.models import Team

    teams = db.query(Team).all()
    factors_list = []

    for team in teams:
        from backend.ingestion.team_ingestion import get_team_defensive_four_factors
        f = get_team_defensive_four_factors(db, team.id)
        if f:
            factors_list.append(f)

    if not factors_list:
        return None

    def avg(key: str) -> Optional[float]:
        values = [f[key] for f in factors_list if f.get(key) is not None]
        return sum(values) / len(values) if values else None

    return {
        "efg_allowed": avg("efg_allowed"),
        "tov_forced": avg("tov_forced"),
        "orb_denied": avg("orb_denied"),
        "ftr_allowed": avg("ftr_allowed"),
    }
