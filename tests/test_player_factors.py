"""
Unit tests for backend/factors/player_factors.py.

Uses in-memory SQLite with seeded game log data.
"""

from datetime import date, timedelta

import pytest

from backend.db.models import Player, PlayerGameLog, Team, TeamGameStats
from backend.factors.player_factors import (
    compute_player_rolling_factors,
    get_player_rolling_minutes,
    MIN_GAMES_REQUIRED,
)


def _add_game_log(
    db_session,
    player,
    team,
    game_num: int,
    days_ago: int,
    fgm=8, fg3m=2, fga=16, ftm=3, fta=4, oreb=2, tov=2, mins=30.0,
):
    """Helper: insert a PlayerGameLog row."""
    gid = f"TEST{game_num:04d}"
    game_date = date.today() - timedelta(days=days_ago)
    db_session.add(
        PlayerGameLog(
            player_id=player.id,
            game_id=gid,
            game_date=game_date,
            team_id=team.id,
            minutes_played=mins,
            fgm=fgm, fg3m=fg3m, fga=fga,
            ftm=ftm, fta=fta,
            oreb=oreb, dreb=5, reb=7,
            tov=tov, pts=fgm * 2,
            plus_minus=5,
        )
    )
    # Add opponent team stats so ORB% can be computed
    opp_team_id = team.id  # simplified: use same team as opponent for test
    db_session.add(
        TeamGameStats(
            team_id=opp_team_id,
            game_id=gid,
            game_date=game_date,
            is_home=False,
            fgm=8, fga=18, fg3m=2, fg3a=6, ftm=3, fta=4,
            oreb=3, dreb=25, tov=2, pts=20,
            opp_fgm=fgm, opp_fga=fga, opp_fg3m=fg3m, opp_fg3a=5,
            opp_ftm=ftm, opp_fta=fta,
            opp_oreb=oreb, opp_dreb=20,
            opp_tov=tov, opp_pts=fgm * 2,
        )
    )
    db_session.commit()
    return gid


class TestComputePlayerRollingFactors:
    def test_expected_use(self, db_session, sample_player, sample_team):
        """Player with 5 recent games should produce valid factors."""
        for i in range(5):
            _add_game_log(db_session, sample_player, sample_team, game_num=i, days_ago=i + 1)

        factors = compute_player_rolling_factors(
            db_session, sample_player.id, date.today(), rolling_n=5, use_cache=False
        )
        assert factors is not None
        assert factors.efg_pct is not None
        assert 0 < factors.efg_pct < 1
        assert factors.tov_pct is not None
        assert 0 < factors.tov_pct < 1
        assert factors.ftr is not None
        assert factors.ftr > 0

    def test_fewer_than_min_games_returns_none(self, db_session, sample_player, sample_team):
        """Player with fewer than MIN_GAMES_REQUIRED games returns None."""
        for i in range(MIN_GAMES_REQUIRED - 1):
            _add_game_log(db_session, sample_player, sample_team, game_num=i, days_ago=i + 1)

        factors = compute_player_rolling_factors(
            db_session, sample_player.id, date.today(), rolling_n=10, use_cache=False
        )
        assert factors is None

    def test_future_games_excluded(self, db_session, sample_player, sample_team):
        """Games on or after as_of_date must not be included in factors."""
        # Add 3 past games and 3 future games
        for i in range(3):
            _add_game_log(db_session, sample_player, sample_team, game_num=i, days_ago=i + 1)
        for i in range(3, 6):
            _add_game_log(db_session, sample_player, sample_team, game_num=i, days_ago=-(i - 2))  # future

        factors = compute_player_rolling_factors(
            db_session, sample_player.id, date.today(), rolling_n=10, use_cache=False
        )
        # Only 3 past games, which is MIN_GAMES_REQUIRED (3), so should succeed
        assert factors is not None

    def test_rolling_window_limits_games(self, db_session, sample_player, sample_team):
        """Rolling window N should only use N most recent games, not all history."""
        # Add 15 games
        for i in range(15):
            _add_game_log(
                db_session, sample_player, sample_team,
                game_num=i, days_ago=i + 1,
                fgm=10 if i < 5 else 5,  # Recent games (i=0..4) have better shooting
            )

        # Rolling 5 (recent games have fgm=10) vs rolling 15 (mix)
        factors_5 = compute_player_rolling_factors(
            db_session, sample_player.id, date.today(), rolling_n=5, use_cache=False
        )
        factors_15 = compute_player_rolling_factors(
            db_session, sample_player.id, date.today(), rolling_n=15, use_cache=False
        )

        assert factors_5 is not None
        assert factors_15 is not None
        # Recent 5 have fgm=10/16, older have fgm=5/16, so recent eFG% > overall
        assert factors_5.efg_pct > factors_15.efg_pct


class TestGetPlayerRollingMinutes:
    def test_expected_use(self, db_session, sample_player, sample_team):
        """Average minutes computed correctly from game logs."""
        for i in range(4):
            _add_game_log(
                db_session, sample_player, sample_team,
                game_num=i, days_ago=i + 1, mins=30.0
            )

        avg = get_player_rolling_minutes(db_session, sample_player.id, date.today(), rolling_n=4)
        assert avg == pytest.approx(30.0)

    def test_no_games_returns_none(self, db_session, sample_player):
        """No game logs → None returned."""
        avg = get_player_rolling_minutes(db_session, sample_player.id, date.today())
        assert avg is None

    def test_variable_minutes(self, db_session, sample_player, sample_team):
        """Variable minutes are averaged correctly."""
        minutes = [20.0, 30.0, 40.0, 10.0]
        for i, m in enumerate(minutes):
            _add_game_log(
                db_session, sample_player, sample_team,
                game_num=i, days_ago=i + 1, mins=m
            )

        avg = get_player_rolling_minutes(
            db_session, sample_player.id, date.today(), rolling_n=4
        )
        assert avg == pytest.approx(sum(minutes) / len(minutes))
