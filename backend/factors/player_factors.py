"""
Player-level Four Factors computation using rolling game log averages.

Factors are cached in player_factor_cache to avoid re-computation on
repeated requests for the same (player, date, rolling_n) combination.
"""

import logging
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.db.models import PlayerGameLog, PlayerFactorCache, TeamGameStats
from backend.factors.formulas import FourFactors, efg_pct, tov_pct, orb_pct, free_throw_rate

logger = logging.getLogger(__name__)

# Minimum games required to compute valid factors
MIN_GAMES_REQUIRED = 3


def compute_player_rolling_factors(
    db: Session,
    player_id: int,
    as_of_date: date,
    rolling_n: int = 10,
    use_cache: bool = True,
) -> Optional[FourFactors]:
    """
    Compute Four Factors for a player using a rolling window of recent games.

    Only considers games played strictly before as_of_date (so we never
    include game-day stats in a pre-game prediction).

    Args:
        db: Active database session.
        player_id: Internal database PK for the player.
        as_of_date: Only use games before this date (exclusive).
        rolling_n: Number of recent games to include in the window.
        use_cache: Whether to read/write the player_factor_cache table.

    Returns:
        FourFactors | None: Computed factors, or None if insufficient data
            (fewer than MIN_GAMES_REQUIRED games found).
    """
    if use_cache:
        cached = _get_cached_factors(db, player_id, as_of_date, rolling_n)
        if cached is not None:
            return cached

    logs = (
        db.query(PlayerGameLog)
        .filter(
            PlayerGameLog.player_id == player_id,
            PlayerGameLog.game_date < as_of_date,
            PlayerGameLog.minutes_played > 0,
        )
        .order_by(PlayerGameLog.game_date.desc())
        .limit(rolling_n)
        .all()
    )

    if len(logs) < MIN_GAMES_REQUIRED:
        logger.debug(
            "Player %d has only %d games before %s (need %d); skipping.",
            player_id,
            len(logs),
            as_of_date,
            MIN_GAMES_REQUIRED,
        )
        return None

    # Aggregate raw totals across all games in the window
    total_fgm = sum(g.fgm for g in logs)
    total_fg3m = sum(g.fg3m for g in logs)
    total_fga = sum(g.fga for g in logs)
    total_fta = sum(g.fta for g in logs)
    total_oreb = sum(g.oreb for g in logs)
    total_tov = sum(g.tov for g in logs)

    # ORB% requires opponent DRB from the same game.
    # Collect opp_dreb per game from team_game_stats.
    total_opp_dreb = _sum_opponent_dreb(db, logs)

    factors = FourFactors(
        efg_pct=efg_pct(total_fgm, total_fg3m, total_fga),
        tov_pct=tov_pct(total_tov, total_fga, total_fta),
        orb_pct=orb_pct(total_oreb, total_opp_dreb),
        ftr=free_throw_rate(total_fta, total_fga),
    )

    avg_minutes = sum(g.minutes_played or 0 for g in logs) / len(logs)

    if use_cache:
        _store_cached_factors(db, player_id, as_of_date, rolling_n, factors, len(logs), avg_minutes)

    return factors


def _sum_opponent_dreb(db: Session, logs: list[PlayerGameLog]) -> int:
    """
    Sum opponent defensive rebounds across a set of player game log entries.

    For each game, looks up the opposing team's DRB from team_game_stats.
    Falls back to 0 for any game where the data is unavailable.

    Args:
        db: Active database session.
        logs: Player game log rows (used for team_id and game_id).

    Returns:
        int: Total opponent defensive rebounds.
    """
    total_opp_dreb = 0
    for log in logs:
        if not log.team_id or not log.game_id:
            continue
        # Find the opponent's team stats for this game
        opp_stats = (
            db.query(TeamGameStats)
            .filter(
                TeamGameStats.game_id == log.game_id,
                TeamGameStats.team_id != log.team_id,
            )
            .first()
        )
        if opp_stats:
            total_opp_dreb += opp_stats.dreb or 0
    return total_opp_dreb


def get_player_rolling_minutes(
    db: Session,
    player_id: int,
    as_of_date: date,
    rolling_n: int = 10,
) -> Optional[float]:
    """
    Compute average minutes per game for a player over a rolling window.

    Args:
        db: Active database session.
        player_id: Internal player PK.
        as_of_date: Only use games before this date.
        rolling_n: Number of recent games to average.

    Returns:
        float | None: Average minutes, or None if no games found.
    """
    logs = (
        db.query(PlayerGameLog)
        .filter(
            PlayerGameLog.player_id == player_id,
            PlayerGameLog.game_date < as_of_date,
            PlayerGameLog.minutes_played > 0,
        )
        .order_by(PlayerGameLog.game_date.desc())
        .limit(rolling_n)
        .all()
    )
    if not logs:
        return None
    return sum(g.minutes_played for g in logs if g.minutes_played) / len(logs)


def _get_cached_factors(
    db: Session,
    player_id: int,
    as_of_date: date,
    rolling_n: int,
) -> Optional[FourFactors]:
    """
    Retrieve factors from the cache table if they exist.

    Args:
        db: Active database session.
        player_id: Internal player PK.
        as_of_date: Cache key date.
        rolling_n: Cache key rolling window.

    Returns:
        FourFactors | None: Cached factors or None if not found.
    """
    row = (
        db.query(PlayerFactorCache)
        .filter_by(player_id=player_id, as_of_date=as_of_date, rolling_n=rolling_n)
        .first()
    )
    if row is None:
        return None
    return FourFactors(
        efg_pct=row.efg_pct,
        tov_pct=row.tov_pct,
        orb_pct=row.orb_pct,
        ftr=row.ftr,
    )


def _store_cached_factors(
    db: Session,
    player_id: int,
    as_of_date: date,
    rolling_n: int,
    factors: FourFactors,
    games_used: int,
    avg_minutes: float,
) -> None:
    """
    Store or update computed factors in the cache table.

    Args:
        db: Active database session.
        player_id: Internal player PK.
        as_of_date: Cache key date.
        rolling_n: Cache key rolling window.
        factors: The computed FourFactors to store.
        games_used: Number of games that went into the computation.
        avg_minutes: Player's average minutes per game in this window.
    """
    existing = (
        db.query(PlayerFactorCache)
        .filter_by(player_id=player_id, as_of_date=as_of_date, rolling_n=rolling_n)
        .first()
    )
    data = {
        "efg_pct": factors.efg_pct,
        "tov_pct": factors.tov_pct,
        "orb_pct": factors.orb_pct,
        "ftr": factors.ftr,
        "avg_minutes": avg_minutes,
        "games_used": games_used,
        "computed_at": datetime.utcnow(),
    }
    if existing:
        for k, v in data.items():
            setattr(existing, k, v)
    else:
        db.add(
            PlayerFactorCache(
                player_id=player_id,
                as_of_date=as_of_date,
                rolling_n=rolling_n,
                **data,
            )
        )
    db.commit()
