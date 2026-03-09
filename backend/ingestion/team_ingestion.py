"""
Team data ingestion — bootstraps teams and fetches season defensive stats.
"""

import logging
from datetime import datetime
from sqlalchemy.orm import Session

from backend.db.models import Team, TeamGameStats
from backend.ingestion import nba_client

logger = logging.getLogger(__name__)


def bootstrap_teams(db: Session) -> int:
    """
    Load all 30 NBA teams from static nba_api data into the database.

    Safe to call repeatedly — uses upsert semantics.

    Args:
        db: Active database session.

    Returns:
        int: Number of teams upserted.
    """
    teams_data = nba_client.get_all_teams()
    count = 0

    for t in teams_data:
        existing = db.query(Team).filter_by(team_id=t["id"]).first()
        if existing:
            existing.abbreviation = t["abbreviation"]
            existing.full_name = t["full_name"]
        else:
            db.add(
                Team(
                    team_id=t["id"],
                    abbreviation=t["abbreviation"],
                    full_name=t["full_name"],
                    conference=t.get("conference"),
                    division=t.get("division"),
                )
            )
            count += 1

    db.commit()
    logger.info("Upserted %d teams.", count)
    return count


def fetch_team_defensive_stats(db: Session, season: str | None = None) -> None:
    """
    Fetch season-aggregate defensive stats for all teams and store them.

    These stats are used to adjust predictions based on opponent defensive
    tendencies. Stored in the team_game_stats table as a pseudo-game with
    game_id="SEASON_DEF".

    Args:
        db: Active database session.
        season: Season string, e.g. "2025-26".
    """
    from backend.config import settings

    season = season or settings.nba_season
    logger.info("Fetching team defensive stats for season %s...", season)

    # Fetch both offensive and defensive aggregates
    try:
        opp_stats = nba_client.get_league_dash_team_stats(season=season, measure_type="Opponent")
    except Exception as exc:
        logger.error("Failed to fetch team defensive stats: %s", exc)
        return

    game_id_sentinel = f"SEASON_DEF_{season.replace('-', '')}"

    for row in opp_stats:
        team = db.query(Team).filter_by(team_id=row.get("TEAM_ID")).first()
        if not team:
            logger.warning("Unknown team ID %s in defensive stats.", row.get("TEAM_ID"))
            continue

        existing = (
            db.query(TeamGameStats)
            .filter_by(team_id=team.id, game_id=game_id_sentinel)
            .first()
        )
        data = {
            "team_id": team.id,
            "game_id": game_id_sentinel,
            "game_date": datetime.today().date(),
            "is_home": False,
            "opp_fgm": int(row.get("FGM", 0)),
            "opp_fga": int(row.get("FGA", 0)),
            "opp_fg3m": int(row.get("FG3M", 0)),
            "opp_fg3a": int(row.get("FG3A", 0)),
            "opp_ftm": int(row.get("FTM", 0)),
            "opp_fta": int(row.get("FTA", 0)),
            "opp_oreb": int(row.get("OREB", 0)),
            "opp_dreb": int(row.get("DREB", 0)),
            "opp_tov": int(row.get("TOV", 0)),
            "opp_pts": int(row.get("PTS", 0)),
            "fetched_at": datetime.utcnow(),
        }
        if existing:
            for k, v in data.items():
                setattr(existing, k, v)
        else:
            db.add(TeamGameStats(**data))

    db.commit()
    logger.info("Stored defensive stats for %d teams.", len(opp_stats))


def get_team_defensive_four_factors(db: Session, team_id: int, season: str | None = None) -> dict | None:
    """
    Retrieve precomputed defensive Four Factors for a team from stored aggregate data.

    Args:
        db: Active database session.
        team_id: Internal team PK (not nba_api team_id).
        season: Season string for the sentinel game_id lookup.

    Returns:
        dict | None: Keys efg_allowed, tov_forced, orb_denied, ftr_allowed, or None.
    """
    from backend.config import settings
    from backend.factors.formulas import efg_pct, tov_pct, orb_pct, free_throw_rate

    season = season or settings.nba_season
    game_id_sentinel = f"SEASON_DEF_{season.replace('-', '')}"

    row = (
        db.query(TeamGameStats)
        .filter_by(team_id=team_id, game_id=game_id_sentinel)
        .first()
    )
    if not row or row.opp_fga == 0:
        return None

    return {
        "efg_allowed": efg_pct(row.opp_fgm, row.opp_fg3m, row.opp_fga),
        "tov_forced": tov_pct(row.opp_tov, row.opp_fga, row.opp_fta),
        "orb_denied": orb_pct(row.opp_oreb, row.opp_dreb),  # from opp perspective
        "ftr_allowed": free_throw_rate(row.opp_fta, row.opp_fga),
    }
