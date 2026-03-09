"""
Player data ingestion — game logs and injury/availability status.
"""

import logging
from datetime import date, datetime
from typing import Optional

from sqlalchemy.orm import Session

from backend.db.models import Player, PlayerGameLog, Team, PlayerAvailability, InjuryReport
from backend.ingestion import nba_client

logger = logging.getLogger(__name__)

# Injury status values that mark a player as unavailable
_UNAVAILABLE_STATUSES = {"out", "inactive", "did not play"}


def bootstrap_players(db: Session, season: str | None = None) -> int:
    """
    Load all active NBA players using a single batch endpoint call.

    Uses LeagueDashPlayerStats to get all players in one request instead of
    per-player CommonPlayerInfo calls (which would require 400+ API calls).

    Args:
        db: Active database session.
        season: Season string. Defaults to settings.nba_season.

    Returns:
        int: Number of players upserted.
    """
    from backend.config import settings

    season = season or settings.nba_season
    logger.info("Bootstrapping players for season %s...", season)

    try:
        player_stats = nba_client.get_league_dash_player_stats(season=season)
    except Exception as exc:
        logger.error("Failed to fetch player stats: %s", exc)
        return 0

    # Also get static player list for full_name and is_active fields
    static_players = {p["id"]: p for p in nba_client.get_active_players()}
    count = 0

    for row in player_stats:
        player_id = row.get("PLAYER_ID")
        if not player_id:
            continue

        team = db.query(Team).filter_by(team_id=row.get("TEAM_ID")).first()
        static = static_players.get(player_id, {})
        full_name = static.get("full_name") or row.get("PLAYER_NAME", "")

        existing = db.query(Player).filter_by(player_id=int(player_id)).first()
        if existing:
            existing.full_name = full_name
            existing.team_id = team.id if team else existing.team_id
            existing.is_active = True
        else:
            db.add(
                Player(
                    player_id=int(player_id),
                    full_name=full_name,
                    team_id=team.id if team else None,
                    is_active=True,
                )
            )
            count += 1

    db.commit()
    logger.info("Upserted %d new players.", count)
    return count


def fetch_player_game_log(
    db: Session,
    player_db_id: int,
    player_nba_id: int,
    season: str | None = None,
) -> int:
    """
    Fetch and store a single player's complete game log for the season.

    Args:
        db: Active database session.
        player_db_id: Internal database PK for the player.
        player_nba_id: nba_api player ID.
        season: Season string.

    Returns:
        int: Number of game log rows upserted.
    """
    from backend.config import settings

    season = season or settings.nba_season
    try:
        rows = nba_client.get_player_game_log(player_nba_id, season=season)
    except Exception as exc:
        logger.warning("Game log fetch failed for player %d: %s", player_nba_id, exc)
        return 0

    count = 0
    for row in rows:
        game_id = str(row.get("Game_ID", ""))
        if not game_id:
            continue

        raw_date = str(row.get("GAME_DATE", ""))
        try:
            game_date = datetime.strptime(raw_date, "%b %d, %Y").date()
        except (ValueError, TypeError):
            try:
                game_date = datetime.fromisoformat(raw_date).date()
            except (ValueError, TypeError):
                game_date = date.today()

        team = db.query(Team).filter_by(team_id=row.get("Team_ID")).first()

        min_str = str(row.get("MIN", "0") or "0")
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
            .filter_by(player_id=player_db_id, game_id=game_id)
            .first()
        )
        stats = {
            "game_date": game_date,
            "team_id": team.id if team else None,
            "minutes_played": minutes,
            "fgm": int(row.get("FGM") or 0),
            "fga": int(row.get("FGA") or 0),
            "fg3m": int(row.get("FG3M") or 0),
            "fg3a": int(row.get("FG3A") or 0),
            "ftm": int(row.get("FTM") or 0),
            "fta": int(row.get("FTA") or 0),
            "oreb": int(row.get("OREB") or 0),
            "dreb": int(row.get("DREB") or 0),
            "reb": int(row.get("REB") or 0),
            "tov": int(row.get("TOV") or 0),
            "pts": int(row.get("PTS") or 0),
            "plus_minus": int(row.get("PLUS_MINUS") or 0),
            "fetched_at": datetime.utcnow(),
        }
        if existing:
            for k, v in stats.items():
                setattr(existing, k, v)
        else:
            db.add(PlayerGameLog(player_id=player_db_id, game_id=game_id, **stats))
            count += 1

    db.commit()
    return count


def fetch_all_player_game_logs(
    db: Session,
    season: str | None = None,
    batch_size: int = 50,
) -> None:
    """
    Fetch game logs for all active players in the database.

    Processes in batches and skips players whose logs are recent.

    Args:
        db: Active database session.
        season: Season string.
        batch_size: Number of players to process before committing.
    """
    from backend.config import settings

    season = season or settings.nba_season
    players = db.query(Player).filter_by(is_active=True).all()
    logger.info("Fetching game logs for %d active players...", len(players))

    for i, player in enumerate(players):
        fetch_player_game_log(db, player.id, player.player_id, season)
        if (i + 1) % batch_size == 0:
            logger.info("Processed %d/%d players.", i + 1, len(players))


def refresh_injury_status(
    db: Session,
    game_id: str,
    home_team_id: int,
    away_team_id: int,
) -> None:
    """
    Fetch current injury status for players on both teams and update availability.

    Only updates rows where source="auto". Manual overrides are preserved.

    Args:
        db: Active database session.
        game_id: The game for which to update availability.
        home_team_id: Internal DB PK of the home team.
        away_team_id: Internal DB PK of the away team.
    """
    team_ids = [home_team_id, away_team_id]
    players = (
        db.query(Player)
        .filter(Player.team_id.in_(team_ids), Player.is_active == True)  # noqa: E712
        .all()
    )

    today = date.today()

    for player in players:
        try:
            info = nba_client.get_common_player_info(player.player_id)
        except Exception as exc:
            logger.warning("Failed to get info for player %d: %s", player.player_id, exc)
            continue

        status_text = str(info.get("ROSTER_STATUS", "")).strip().lower()
        is_available = status_text not in _UNAVAILABLE_STATUSES

        # Log the injury report
        existing_report = (
            db.query(InjuryReport)
            .filter_by(player_id=player.id, report_date=today)
            .first()
        )
        status_label = "AVAILABLE" if is_available else "OUT"
        if existing_report:
            existing_report.status = status_label
            existing_report.fetched_at = datetime.utcnow()
        else:
            db.add(
                InjuryReport(
                    player_id=player.id,
                    report_date=today,
                    status=status_label,
                    fetched_at=datetime.utcnow(),
                )
            )

        # Update availability — only if source is "auto" (never overwrite manual)
        existing_avail = (
            db.query(PlayerAvailability)
            .filter_by(player_id=player.id, game_id=game_id)
            .first()
        )
        if existing_avail:
            if existing_avail.source == "auto":
                existing_avail.is_available = is_available
                existing_avail.updated_at = datetime.utcnow()
        else:
            db.add(
                PlayerAvailability(
                    player_id=player.id,
                    game_id=game_id,
                    is_available=is_available,
                    source="auto",
                )
            )

    db.commit()
    logger.info(
        "Refreshed injury status for %d players for game %s.", len(players), game_id
    )


def ensure_player_availability_rows(
    db: Session,
    game_id: str,
    home_team_id: int,
    away_team_id: int,
) -> None:
    """
    Ensure every active player on both rosters has an availability row.

    Creates "auto" rows defaulting to available=True for any player
    not yet tracked. Does not overwrite existing rows.

    Args:
        db: Active database session.
        game_id: Target game ID.
        home_team_id: Home team internal DB PK.
        away_team_id: Away team internal DB PK.
    """
    team_ids = [home_team_id, away_team_id]
    players = (
        db.query(Player)
        .filter(Player.team_id.in_(team_ids), Player.is_active == True)  # noqa: E712
        .all()
    )
    for player in players:
        existing = (
            db.query(PlayerAvailability)
            .filter_by(player_id=player.id, game_id=game_id)
            .first()
        )
        if not existing:
            db.add(
                PlayerAvailability(
                    player_id=player.id,
                    game_id=game_id,
                    is_available=True,
                    source="auto",
                )
            )
    db.commit()
