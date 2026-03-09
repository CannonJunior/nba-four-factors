"""
Compute actual Four Factors from completed game box score data.

For completed games, we compute actual Four Factors from the stored
team_game_stats rows and store them in game_actuals for comparison
against predictions.
"""

import logging
from datetime import datetime

from sqlalchemy.orm import Session

from backend.db.models import Game, TeamGameStats, GameActuals
from backend.factors.formulas import (
    FourFactors,
    FactorWeights,
    efg_pct,
    tov_pct,
    orb_pct,
    free_throw_rate,
    composite_score,
)

logger = logging.getLogger(__name__)


def _compute_team_factors_from_stats(stats: TeamGameStats) -> FourFactors:
    """
    Compute Four Factors for a team from their TeamGameStats row.

    Args:
        stats: TeamGameStats ORM row containing offensive totals.

    Returns:
        FourFactors: Computed actual factors.
    """
    return FourFactors(
        efg_pct=efg_pct(stats.fgm, stats.fg3m, stats.fga),
        tov_pct=tov_pct(stats.tov, stats.fga, stats.fta),
        # ORB%: team's offensive boards vs opponent's defensive boards
        orb_pct=orb_pct(stats.oreb, stats.opp_dreb),
        ftr=free_throw_rate(stats.fta, stats.fga),
    )


def compute_game_actuals(
    db: Session,
    game: Game,
    weights: FactorWeights | None = None,
) -> GameActuals | None:
    """
    Compute actual Four Factors for both teams in a completed game.

    Args:
        db: Active database session.
        game: Completed game ORM object (status must be "final").
        weights: Factor weights for composite score. Defaults to 40/25/20/15.

    Returns:
        GameActuals | None: The computed (and stored) actuals, or None
            if the game is not final or box score data is missing.
    """
    if game.status != "final":
        logger.debug("Game %s is not final; skipping actuals computation.", game.game_id)
        return None

    if weights is None:
        weights = FactorWeights()

    home_stats = (
        db.query(TeamGameStats)
        .filter_by(team_id=game.home_team_id, game_id=game.game_id)
        .first()
    )
    away_stats = (
        db.query(TeamGameStats)
        .filter_by(team_id=game.away_team_id, game_id=game.game_id)
        .first()
    )

    if not home_stats or not away_stats:
        logger.warning(
            "Missing team stats for game %s; cannot compute actuals.", game.game_id
        )
        return None

    home_factors = _compute_team_factors_from_stats(home_stats)
    away_factors = _compute_team_factors_from_stats(away_stats)

    home_comp = composite_score(home_factors, weights)
    away_comp = composite_score(away_factors, weights)

    # Determine winner from actual scores
    actual_winner: str | None = None
    if game.home_score is not None and game.away_score is not None:
        if game.home_score > game.away_score:
            actual_winner = "home"
        elif game.away_score > game.home_score:
            actual_winner = "away"
        # ties are not possible in NBA but handle gracefully

    existing = db.query(GameActuals).filter_by(game_id=game.game_id).first()
    data = {
        "home_efg_pct": home_factors.efg_pct,
        "home_tov_pct": home_factors.tov_pct,
        "home_orb_pct": home_factors.orb_pct,
        "home_ftr": home_factors.ftr,
        "home_composite": home_comp,
        "away_efg_pct": away_factors.efg_pct,
        "away_tov_pct": away_factors.tov_pct,
        "away_orb_pct": away_factors.orb_pct,
        "away_ftr": away_factors.ftr,
        "away_composite": away_comp,
        "actual_winner": actual_winner,
        "computed_at": datetime.utcnow(),
    }
    if existing:
        for k, v in data.items():
            setattr(existing, k, v)
    else:
        existing = GameActuals(game_id=game.game_id, **data)
        db.add(existing)

    db.commit()
    db.refresh(existing)
    return existing


def compute_all_game_actuals(
    db: Session,
    weights: FactorWeights | None = None,
) -> int:
    """
    Compute and store actual Four Factors for all completed games.

    Args:
        db: Active database session.
        weights: Factor weights for composite score.

    Returns:
        int: Number of games successfully processed.
    """
    completed_games = (
        db.query(Game)
        .filter(Game.status == "final")
        .all()
    )
    count = 0
    for game in completed_games:
        result = compute_game_actuals(db, game, weights)
        if result is not None:
            count += 1
    logger.info("Computed actuals for %d/%d completed games.", count, len(completed_games))
    return count
