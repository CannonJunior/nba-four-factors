"""
Game schedule and box score ingestion.

Fetches NBA game schedules for March 2026, stores them in the games table,
and for completed games fetches and stores box score data.
"""

import logging
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.db.models import Game, Team, TeamGameStats, PlayerGameLog, Player
from backend.ingestion import nba_client

logger = logging.getLogger(__name__)

def _parse_status(status_text: str) -> str:
    """
    Map nba_api game status text to our internal status string.

    Args:
        status_text: Status from nba_api (e.g. "Final", "7:30 pm ET").

    Returns:
        str: "scheduled", "in_progress", or "final".
    """
    text = (status_text or "").strip().lower()
    if "final" in text:
        return "final"
    if any(x in text for x in ["pm", "am", "et", "pt", "ct", "mt"]):
        return "scheduled"
    if "halftime" in text or "qtr" in text:
        return "in_progress"
    return "scheduled"


def fetch_games_for_range(
    db: Session,
    date_from: str,
    date_to: str,
    season: Optional[str] = None,
) -> int:
    """
    Fetch the game schedule for a date range and upsert into the games table.

    Args:
        db: Active database session.
        date_from: Start date in "MM/DD/YYYY" format.
        date_to: End date in "MM/DD/YYYY" format.
        season: Season string. Defaults to settings.nba_season.

    Returns:
        int: Number of games upserted.
    """
    from backend.config import settings

    season = season or settings.nba_season
    logger.info("Fetching games from %s to %s (season %s)...", date_from, date_to, season)

    rows = nba_client.get_league_game_log(date_from, date_to, season)

    # nba_api returns two rows per game (one per team); de-duplicate by game_id
    seen_game_ids: set[str] = set()
    count = 0

    for row in rows:
        game_id = str(row.get("GAME_ID", ""))
        if not game_id or game_id in seen_game_ids:
            continue

        # Find both rows for this game_id to determine home/away
        seen_game_ids.add(game_id)

    # Re-process: group by game_id and build proper home/away pairings
    games_by_id: dict[str, list[dict]] = {}
    for row in rows:
        gid = str(row.get("GAME_ID", ""))
        if gid:
            games_by_id.setdefault(gid, []).append(row)

    for game_id, team_rows in games_by_id.items():
        home_row = None
        away_row = None
        for r in team_rows:
            if "vs." in r.get("MATCHUP", ""):
                home_row = r
            else:
                away_row = r

        if not home_row or not away_row:
            # Fallback: take first as home, second as away
            home_row = team_rows[0]
            away_row = team_rows[1] if len(team_rows) > 1 else team_rows[0]

        home_team = db.query(Team).filter_by(team_id=home_row.get("TEAM_ID")).first()
        away_team = db.query(Team).filter_by(team_id=away_row.get("TEAM_ID")).first()

        if not home_team or not away_team:
            logger.warning("Unknown teams for game %s; skipping.", game_id)
            continue

        # Parse date: nba_api returns "2026-03-01T00:00:00"
        raw_date = home_row.get("GAME_DATE", "")
        try:
            game_date = datetime.fromisoformat(raw_date).date()
        except (ValueError, TypeError):
            logger.warning("Cannot parse date '%s' for game %s.", raw_date, game_id)
            continue

        status_str = _parse_status(home_row.get("GAME_STATUS_TEXT", ""))
        home_score = home_row.get("PTS")
        away_score = away_row.get("PTS")

        # If both teams have scores the game is definitively complete,
        # regardless of what GAME_STATUS_TEXT says.
        if home_score is not None and away_score is not None and status_str != "final":
            status_str = "final"

        existing = db.query(Game).filter_by(game_id=game_id).first()
        if existing:
            existing.status = status_str
            existing.home_score = int(home_score) if home_score is not None else None
            existing.away_score = int(away_score) if away_score is not None else None
            existing.fetched_at = datetime.utcnow()
        else:
            db.add(
                Game(
                    game_id=game_id,
                    game_date=game_date,
                    home_team_id=home_team.id,
                    away_team_id=away_team.id,
                    status=status_str,
                    home_score=int(home_score) if home_score is not None else None,
                    away_score=int(away_score) if away_score is not None else None,
                    season=season,
                    fetched_at=datetime.utcnow(),
                )
            )
            count += 1

    db.commit()
    logger.info("Upserted %d new games.", count)
    return count


def fetch_box_score(db: Session, game_id: str) -> bool:
    """
    Fetch box score for a completed game and store player + team stats.

    Args:
        db: Active database session.
        game_id: nba_api game ID.

    Returns:
        bool: True if successful, False on error.
    """
    logger.info("Fetching box score for game %s...", game_id)
    try:
        data = nba_client.get_box_score(game_id)
    except Exception as exc:
        logger.error("Box score fetch failed for %s: %s", game_id, exc)
        return False

    player_rows = data.get("player_stats", [])
    team_rows = data.get("team_stats", [])

    _store_player_stats(db, game_id, player_rows)
    _store_team_stats(db, game_id, team_rows)

    db.commit()
    return True


def _store_player_stats(db: Session, game_id: str, rows: list[dict]) -> None:
    """
    Upsert player box score rows into player_game_logs.

    Handles BoxScoreTraditionalV3 camelCase field names.

    Args:
        db: Active database session.
        game_id: nba_api game ID.
        rows: Player stat rows from BoxScoreTraditionalV3 (camelCase fields).
    """
    # Resolve game date from the games table (V3 has no GAME_DATE field)
    game_record = db.query(Game).filter_by(game_id=game_id).first()
    game_date_val: date = game_record.game_date if game_record else date.today()

    for row in rows:
        # V3 uses camelCase: personId instead of PLAYER_ID
        pid = row.get("personId")
        if not pid:
            continue

        player = db.query(Player).filter_by(player_id=int(pid)).first()
        if not player:
            logger.debug("Player %s not in DB; skipping box score row.", pid)
            continue

        team = db.query(Team).filter_by(team_id=row.get("teamId")).first()

        # V3 minutes field is "MM:SS" string
        min_str = str(row.get("minutes", "0") or "0")
        try:
            if ":" in min_str:
                parts = min_str.split(":")
                minutes = int(parts[0]) + int(parts[1]) / 60
            else:
                minutes = float(min_str)
        except (ValueError, IndexError):
            minutes = 0.0

        existing = (
            db.query(PlayerGameLog)
            .filter_by(player_id=player.id, game_id=game_id)
            .first()
        )
        stats = {
            "game_date": game_date_val,
            "team_id": team.id if team else None,
            "minutes_played": minutes,
            "fgm": int(row.get("fieldGoalsMade") or 0),
            "fga": int(row.get("fieldGoalsAttempted") or 0),
            "fg3m": int(row.get("threePointersMade") or 0),
            "fg3a": int(row.get("threePointersAttempted") or 0),
            "ftm": int(row.get("freeThrowsMade") or 0),
            "fta": int(row.get("freeThrowsAttempted") or 0),
            "oreb": int(row.get("reboundsOffensive") or 0),
            "dreb": int(row.get("reboundsDefensive") or 0),
            "reb": int(row.get("reboundsTotal") or 0),
            "tov": int(row.get("turnovers") or 0),
            "pts": int(row.get("points") or 0),
            "plus_minus": int(row.get("plusMinusPoints") or 0),
            "fetched_at": datetime.utcnow(),
        }
        if existing:
            for k, v in stats.items():
                setattr(existing, k, v)
        else:
            db.add(PlayerGameLog(player_id=player.id, game_id=game_id, **stats))


def _store_team_stats(db: Session, game_id: str, rows: list[dict]) -> None:
    """
    Upsert team-level totals and their corresponding opponent stats.

    Handles BoxScoreTraditionalV3 camelCase field names. V3 team totals frame
    has no MATCHUP or GAME_DATE — these are resolved from the games table.

    Args:
        db: Active database session.
        game_id: nba_api game ID.
        rows: Team total stat rows from BoxScoreTraditionalV3 frame 2 (2 rows).
    """
    if len(rows) < 2:
        return

    # Resolve game metadata from DB (V3 has no MATCHUP or GAME_DATE in team rows)
    game_record = db.query(Game).filter_by(game_id=game_id).first()
    game_date_val: date = game_record.game_date if game_record else date.today()

    for i, row in enumerate(rows):
        opp_row = rows[1 - i]
        nba_team_id = row.get("teamId")
        team = db.query(Team).filter_by(team_id=nba_team_id).first()
        opp_team = db.query(Team).filter_by(team_id=opp_row.get("teamId")).first()
        if not team:
            continue

        # Determine home/away from the game record
        is_home = (
            team.id == game_record.home_team_id if game_record and team else False
        )

        existing = (
            db.query(TeamGameStats)
            .filter_by(team_id=team.id, game_id=game_id)
            .first()
        )
        stats = {
            "game_date": game_date_val,
            "is_home": is_home,
            "opp_team_id": opp_team.id if opp_team else None,
            "fgm": int(row.get("fieldGoalsMade") or 0),
            "fga": int(row.get("fieldGoalsAttempted") or 0),
            "fg3m": int(row.get("threePointersMade") or 0),
            "fg3a": int(row.get("threePointersAttempted") or 0),
            "ftm": int(row.get("freeThrowsMade") or 0),
            "fta": int(row.get("freeThrowsAttempted") or 0),
            "oreb": int(row.get("reboundsOffensive") or 0),
            "dreb": int(row.get("reboundsDefensive") or 0),
            "tov": int(row.get("turnovers") or 0),
            "pts": int(row.get("points") or 0),
            "opp_fgm": int(opp_row.get("fieldGoalsMade") or 0),
            "opp_fga": int(opp_row.get("fieldGoalsAttempted") or 0),
            "opp_fg3m": int(opp_row.get("threePointersMade") or 0),
            "opp_fg3a": int(opp_row.get("threePointersAttempted") or 0),
            "opp_ftm": int(opp_row.get("freeThrowsMade") or 0),
            "opp_fta": int(opp_row.get("freeThrowsAttempted") or 0),
            "opp_oreb": int(opp_row.get("reboundsOffensive") or 0),
            "opp_dreb": int(opp_row.get("reboundsDefensive") or 0),
            "opp_tov": int(opp_row.get("turnovers") or 0),
            "opp_pts": int(opp_row.get("points") or 0),
            "fetched_at": datetime.utcnow(),
        }
        if existing:
            for k, v in stats.items():
                setattr(existing, k, v)
        else:
            db.add(TeamGameStats(team_id=team.id, game_id=game_id, **stats))


def fetch_all_completed_box_scores(db: Session, season: str | None = None) -> int:
    """
    Fetch box scores for all completed games not yet stored.

    Args:
        db: Active database session.
        season: Season filter string.

    Returns:
        int: Number of box scores successfully fetched.
    """
    from backend.config import settings
    from backend.db.models import TeamGameStats

    season = season or settings.nba_season
    completed_games = (
        db.query(Game)
        .filter(Game.status == "final", Game.season == season)
        .all()
    )

    count = 0
    for game in completed_games:
        # Skip if team stats already stored for this game
        existing = (
            db.query(TeamGameStats)
            .filter_by(game_id=game.game_id)
            .first()
        )
        # Exclude season-aggregate sentinel rows
        if existing and not game.game_id.startswith("SEASON_"):
            continue
        if fetch_box_score(db, game.game_id):
            count += 1

    logger.info("Fetched %d box scores.", count)
    return count
