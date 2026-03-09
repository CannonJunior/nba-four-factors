"""
Rate-limited wrapper around the nba_api library.

All calls to stats.nba.com go through this module to ensure consistent
rate limiting (600ms minimum between calls) and retry behavior (exponential
backoff on timeout). This prevents throttling and 429 errors.
"""

import logging
import time
from typing import Any, Callable, TypeVar

from backend.config import settings

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Track time of last API call for rate limiting
_last_call_time: float = 0.0


def _rate_limit() -> None:
    """
    Sleep until the minimum delay since the last API call has elapsed.

    Enforces settings.nba_api_rate_limit_ms milliseconds between calls.
    """
    global _last_call_time
    elapsed_ms = (time.monotonic() - _last_call_time) * 1000
    wait_ms = settings.nba_api_rate_limit_ms - elapsed_ms
    if wait_ms > 0:
        time.sleep(wait_ms / 1000)
    _last_call_time = time.monotonic()


def call_nba_api(api_callable: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """
    Call an nba_api endpoint with rate limiting and retry logic.

    Retries up to settings.nba_api_max_retries times on timeout or
    connection errors, using exponential backoff (1s → 2s → 4s).

    Args:
        api_callable: The nba_api endpoint class or function to call.
        *args: Positional arguments forwarded to api_callable.
        **kwargs: Keyword arguments forwarded to api_callable.

    Returns:
        T: The result of the api_callable.

    Raises:
        Exception: Re-raises the last exception if all retries are exhausted.
    """
    last_error: Exception | None = None

    for attempt in range(settings.nba_api_max_retries + 1):
        try:
            _rate_limit()
            logger.debug(
                "nba_api call: %s (attempt %d/%d)",
                getattr(api_callable, "__name__", str(api_callable)),
                attempt + 1,
                settings.nba_api_max_retries + 1,
            )
            result = api_callable(*args, **kwargs)
            return result
        except Exception as exc:
            last_error = exc
            if attempt < settings.nba_api_max_retries:
                backoff = 2 ** attempt  # 1s, 2s, 4s
                logger.warning(
                    "nba_api call failed (attempt %d): %s — retrying in %ds",
                    attempt + 1,
                    exc,
                    backoff,
                )
                time.sleep(backoff)
            else:
                logger.error(
                    "nba_api call failed after %d attempts: %s",
                    settings.nba_api_max_retries + 1,
                    exc,
                )

    raise last_error  # type: ignore[misc]


def get_active_players() -> list[dict]:
    """
    Return all active NBA players (static data, no API call needed).

    Returns:
        list[dict]: Each dict has keys: id, full_name, first_name, last_name,
            is_active.
    """
    from nba_api.stats.static import players as nba_players

    # Reason: get_active_players() reads from a bundled JSON file —
    # no network request, so no rate limiting required here.
    return nba_players.get_active_players()


def get_all_teams() -> list[dict]:
    """
    Return all 30 NBA teams (static data, no API call needed).

    Returns:
        list[dict]: Each dict has keys: id, full_name, abbreviation,
            nickname, city, state, year_founded.
    """
    from nba_api.stats.static import teams as nba_teams

    return nba_teams.get_teams()


def get_player_game_log(
    player_id: int,
    season: str | None = None,
) -> list[dict]:
    """
    Fetch a player's game log for the specified season.

    Args:
        player_id: nba_api player ID.
        season: Season string like "2025-26". Defaults to settings.nba_season.

    Returns:
        list[dict]: One dict per game, with keys matching PlayerGameLog columns.
    """
    from nba_api.stats.endpoints import playergamelog

    season = season or settings.nba_season
    result = call_nba_api(
        playergamelog.PlayerGameLog,
        player_id=player_id,
        season=season,
        season_type_all_star="Regular Season",
    )
    df = result.get_data_frames()[0]
    return df.to_dict(orient="records")


def get_league_game_log(
    date_from: str,
    date_to: str,
    season: str | None = None,
) -> list[dict]:
    """
    Fetch game schedule/results for all teams within a date range.

    Args:
        date_from: Start date in "MM/DD/YYYY" format.
        date_to: End date in "MM/DD/YYYY" format.
        season: Season string. Defaults to settings.nba_season.

    Returns:
        list[dict]: One dict per team-game entry (two rows per game).
    """
    from nba_api.stats.endpoints import leaguegamelog

    season = season or settings.nba_season
    result = call_nba_api(
        leaguegamelog.LeagueGameLog,
        season=season,
        date_from_nullable=date_from,
        date_to_nullable=date_to,
        season_type_all_star="Regular Season",
    )
    df = result.get_data_frames()[0]
    return df.to_dict(orient="records")


def get_box_score(game_id: str) -> dict[str, list[dict]]:
    """
    Fetch the traditional box score for a completed game.

    Uses BoxScoreTraditionalV3 (V2 is deprecated for the 2025-26 season).
    V3 frame layout: 0=player stats, 1=starters/bench split, 2=team totals.

    Args:
        game_id: nba_api game ID (e.g. "0022500800").

    Returns:
        dict with keys:
            "player_stats": list of per-player stat dicts (camelCase fields).
            "team_stats": list of per-team total stat dicts (2 entries, camelCase).
    """
    from nba_api.stats.endpoints import boxscoretraditionalv3

    result = call_nba_api(
        boxscoretraditionalv3.BoxScoreTraditionalV3,
        game_id=game_id,
    )
    frames = result.get_data_frames()
    return {
        "player_stats": frames[0].to_dict(orient="records"),
        "team_stats": frames[2].to_dict(orient="records"),  # Frame 2 = team totals
    }


def get_league_dash_player_stats(season: str | None = None) -> list[dict]:
    """
    Fetch season-aggregate stats for all players (one API call for all players).

    More efficient than fetching each player individually.

    Args:
        season: Season string. Defaults to settings.nba_season.

    Returns:
        list[dict]: One dict per player with season totals.
    """
    from nba_api.stats.endpoints import leaguedashplayerstats

    season = season or settings.nba_season
    result = call_nba_api(
        leaguedashplayerstats.LeagueDashPlayerStats,
        season=season,
        season_type_all_star="Regular Season",
        per_mode_detailed="Totals",
    )
    df = result.get_data_frames()[0]
    return df.to_dict(orient="records")


def get_league_dash_team_stats(
    season: str | None = None,
    measure_type: str = "Base",
) -> list[dict]:
    """
    Fetch season-aggregate stats for all teams.

    Args:
        season: Season string. Defaults to settings.nba_season.
        measure_type: "Base" for offensive stats, "Defense" for defensive.

    Returns:
        list[dict]: One dict per team.
    """
    from nba_api.stats.endpoints import leaguedashteamstats

    season = season or settings.nba_season
    result = call_nba_api(
        leaguedashteamstats.LeagueDashTeamStats,
        season=season,
        season_type_all_star="Regular Season",
        per_mode_detailed="Totals",
        measure_type_simple=measure_type,
    )
    df = result.get_data_frames()[0]
    return df.to_dict(orient="records")


def get_common_player_info(player_id: int) -> dict:
    """
    Fetch player info including current team and injury status.

    Args:
        player_id: nba_api player ID.

    Returns:
        dict: Player info from CommonPlayerInfo endpoint.
    """
    from nba_api.stats.endpoints import commonplayerinfo

    result = call_nba_api(
        commonplayerinfo.CommonPlayerInfo,
        player_id=player_id,
    )
    df = result.get_data_frames()[0]
    return df.to_dict(orient="records")[0] if not df.empty else {}
