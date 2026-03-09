"""
Unit tests for backend/factors/formulas.py.

These tests cover pure math functions only — no database, no network.
Each function has at least: expected use, edge case, and failure/guard case.
"""

import math
import pytest

from backend.factors.formulas import (
    FourFactors,
    FactorWeights,
    efg_pct,
    tov_pct,
    orb_pct,
    free_throw_rate,
    composite_score,
    win_probability,
    weighted_average_factors,
    apply_defensive_adjustment,
)


# ---------------------------------------------------------------------------
# eFG%
# ---------------------------------------------------------------------------


class TestEfgPct:
    def test_expected_use(self):
        """Standard game: 10 FGM (3 of which were 3-pointers), 20 FGA."""
        # (10 + 0.5 * 3) / 20 = 11.5 / 20 = 0.575
        result = efg_pct(fgm=10, fg3m=3, fga=20)
        assert result == pytest.approx(0.575)

    def test_no_three_pointers(self):
        """Two-point only: eFG% = FG% when no threes."""
        result = efg_pct(fgm=5, fg3m=0, fga=10)
        assert result == pytest.approx(0.50)

    def test_zero_fga_returns_none(self):
        """Zero FGA is undefined — return None rather than dividing by zero."""
        result = efg_pct(fgm=0, fg3m=0, fga=0)
        assert result is None

    def test_all_threes(self):
        """All makes are three-pointers: eFG% > regular FG%."""
        # (5 + 0.5 * 5) / 10 = 7.5 / 10 = 0.75
        result = efg_pct(fgm=5, fg3m=5, fga=10)
        assert result == pytest.approx(0.75)

    def test_efg_is_always_above_fg_pct_when_3pm_positive(self):
        """eFG% must be >= FG% when any three-pointers are made."""
        result = efg_pct(fgm=8, fg3m=2, fga=20)
        fg = 8 / 20
        assert result > fg


# ---------------------------------------------------------------------------
# TOV%
# ---------------------------------------------------------------------------


class TestTovPct:
    def test_expected_use(self):
        """Typical NBA game slice: 10 FGA, 4 FTA, 2 TOV."""
        # 2 / (10 + 0.44 * 4 + 2) = 2 / 13.76 ≈ 0.1453
        result = tov_pct(tov=2, fga=10, fta=4)
        assert result == pytest.approx(2 / (10 + 1.76 + 2), rel=1e-5)

    def test_zero_turnovers(self):
        """No turnovers means TOV% = 0."""
        result = tov_pct(tov=0, fga=15, fta=5)
        assert result == pytest.approx(0.0)

    def test_zero_denominator_returns_none(self):
        """All zero inputs — denominator is zero, return None."""
        result = tov_pct(tov=0, fga=0, fta=0)
        assert result is None

    def test_tov_pct_in_valid_range(self):
        """TOV% must be between 0 and 1 inclusive for realistic inputs."""
        result = tov_pct(tov=5, fga=20, fta=8)
        assert 0.0 <= result <= 1.0


# ---------------------------------------------------------------------------
# ORB%
# ---------------------------------------------------------------------------


class TestOrbPct:
    def test_expected_use(self):
        """Team gets 10 offensive boards, opponent gets 30 defensive boards."""
        result = orb_pct(player_oreb=10, opp_dreb=30)
        assert result == pytest.approx(10 / 40)

    def test_zero_rebounds_both_returns_none(self):
        """Both zero — undefined, return None."""
        result = orb_pct(player_oreb=0, opp_dreb=0)
        assert result is None

    def test_all_offensive_rebounds(self):
        """Team gets all available offensive boards: ORB% = 1.0."""
        result = orb_pct(player_oreb=15, opp_dreb=0)
        assert result == pytest.approx(1.0)

    def test_no_offensive_rebounds(self):
        """Team gets none: ORB% = 0.0."""
        result = orb_pct(player_oreb=0, opp_dreb=20)
        assert result == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# FTR
# ---------------------------------------------------------------------------


class TestFreeThrowRate:
    def test_expected_use(self):
        """10 FTA, 25 FGA -> FTR = 0.40."""
        result = free_throw_rate(fta=10, fga=25)
        assert result == pytest.approx(0.40)

    def test_zero_fga_returns_none(self):
        """Cannot compute FTR without field goal attempts."""
        result = free_throw_rate(fta=5, fga=0)
        assert result is None

    def test_zero_fta(self):
        """No free throws: FTR = 0."""
        result = free_throw_rate(fta=0, fga=20)
        assert result == pytest.approx(0.0)


# ---------------------------------------------------------------------------
# FactorWeights validation
# ---------------------------------------------------------------------------


class TestFactorWeights:
    def test_default_weights_sum_to_one(self):
        """Default weights must sum to 1.0."""
        w = FactorWeights()
        assert abs(w.efg + w.tov + w.orb + w.ftr - 1.0) < 0.001

    def test_custom_valid_weights(self):
        """User can supply custom weights as long as they sum to 1.0."""
        w = FactorWeights(efg=0.35, tov=0.30, orb=0.20, ftr=0.15)
        assert abs(w.efg + w.tov + w.orb + w.ftr - 1.0) < 0.001

    def test_invalid_weights_raise_value_error(self):
        """Weights that don't sum to 1.0 must raise ValueError."""
        with pytest.raises(ValueError, match="must sum to 1.0"):
            FactorWeights(efg=0.50, tov=0.30, orb=0.20, ftr=0.20)


# ---------------------------------------------------------------------------
# Composite Score
# ---------------------------------------------------------------------------


class TestCompositeScore:
    def test_expected_use(self):
        """All factors present — composite is a weighted combination."""
        factors = FourFactors(efg_pct=0.55, tov_pct=0.12, orb_pct=0.30, ftr=0.25)
        weights = FactorWeights()
        result = composite_score(factors, weights)
        expected = 0.40 * 0.55 - 0.25 * 0.12 + 0.20 * 0.30 + 0.15 * 0.25
        assert result == pytest.approx(expected)

    def test_none_factor_returns_none(self):
        """If any factor is None, composite cannot be computed."""
        factors = FourFactors(efg_pct=None, tov_pct=0.12, orb_pct=0.30, ftr=0.25)
        result = composite_score(factors, FactorWeights())
        assert result is None

    def test_higher_efg_increases_composite(self):
        """Better shooting must improve the composite score."""
        base = FourFactors(efg_pct=0.50, tov_pct=0.12, orb_pct=0.25, ftr=0.20)
        better = FourFactors(efg_pct=0.60, tov_pct=0.12, orb_pct=0.25, ftr=0.20)
        w = FactorWeights()
        assert composite_score(better, w) > composite_score(base, w)

    def test_higher_tov_decreases_composite(self):
        """More turnovers must lower the composite score."""
        base = FourFactors(efg_pct=0.52, tov_pct=0.12, orb_pct=0.28, ftr=0.22)
        worse = FourFactors(efg_pct=0.52, tov_pct=0.20, orb_pct=0.28, ftr=0.22)
        w = FactorWeights()
        assert composite_score(worse, w) < composite_score(base, w)


# ---------------------------------------------------------------------------
# Win Probability
# ---------------------------------------------------------------------------


class TestWinProbability:
    def test_even_teams_near_fifty_percent(self):
        """Teams with equal composites plus home advantage: home slightly > 50%."""
        prob = win_probability(0.30, 0.30)
        assert prob > 0.50  # home advantage pushes above 0.5

    def test_dominant_home_team(self):
        """Clear home advantage in composite score → high win probability."""
        prob = win_probability(0.40, 0.25)
        assert prob > 0.80

    def test_dominant_away_team(self):
        """Clear away advantage → low home win probability."""
        # Use a wider gap (0.20 differential) to ensure probability < 0.20
        prob = win_probability(0.20, 0.40)
        assert prob < 0.20

    def test_output_in_zero_one_range(self):
        """Output must always be a valid probability."""
        for diff in [-0.5, -0.2, 0.0, 0.2, 0.5]:
            prob = win_probability(0.30 + diff, 0.30)
            assert 0.0 <= prob <= 1.0

    def test_higher_k_makes_curve_steeper(self):
        """Larger k → more extreme probabilities for same differential."""
        low_k = win_probability(0.35, 0.30, logistic_k=5.0, home_advantage=0.0)
        high_k = win_probability(0.35, 0.30, logistic_k=20.0, home_advantage=0.0)
        # Both should be > 0.5, but high_k should be closer to 1.0
        assert high_k > low_k


# ---------------------------------------------------------------------------
# Weighted Average Factors
# ---------------------------------------------------------------------------


class TestWeightedAverageFactors:
    def test_expected_use(self):
        """Two players with equal minutes: result is simple average."""
        p1 = FourFactors(efg_pct=0.50, tov_pct=0.10, orb_pct=0.20, ftr=0.25)
        p2 = FourFactors(efg_pct=0.60, tov_pct=0.15, orb_pct=0.30, ftr=0.35)
        result = weighted_average_factors([(p1, 20.0), (p2, 20.0)])
        assert result.efg_pct == pytest.approx(0.55)
        assert result.tov_pct == pytest.approx(0.125)

    def test_minutes_weighting(self):
        """Player with more minutes has proportionally more influence."""
        p1 = FourFactors(efg_pct=0.40, tov_pct=0.10, orb_pct=0.20, ftr=0.20)
        p2 = FourFactors(efg_pct=0.60, tov_pct=0.20, orb_pct=0.40, ftr=0.40)
        # p2 plays 3x the minutes → result skewed toward p2
        result = weighted_average_factors([(p1, 10.0), (p2, 30.0)])
        assert result.efg_pct == pytest.approx(0.40 * 0.25 + 0.60 * 0.75)

    def test_none_factor_excluded(self):
        """Players with None factors are skipped for that specific factor."""
        p1 = FourFactors(efg_pct=None, tov_pct=0.10, orb_pct=0.20, ftr=0.20)
        p2 = FourFactors(efg_pct=0.60, tov_pct=0.15, orb_pct=0.30, ftr=0.30)
        result = weighted_average_factors([(p1, 20.0), (p2, 20.0)])
        # efg_pct: only p2 has a value → result = p2's value
        assert result.efg_pct == pytest.approx(0.60)
        # tov_pct: both have values → weighted average
        assert result.tov_pct == pytest.approx(0.125)

    def test_empty_list_returns_all_none(self):
        """No players means no valid factors."""
        result = weighted_average_factors([])
        assert result.efg_pct is None
        assert result.tov_pct is None
        assert result.orb_pct is None
        assert result.ftr is None

    def test_zero_minutes_player_excluded(self):
        """Players with zero expected minutes must not affect the average."""
        p1 = FourFactors(efg_pct=0.40, tov_pct=0.10, orb_pct=0.20, ftr=0.20)
        p2 = FourFactors(efg_pct=0.80, tov_pct=0.30, orb_pct=0.50, ftr=0.60)
        result = weighted_average_factors([(p1, 30.0), (p2, 0.0)])
        # p2 has 0 minutes, should be ignored
        assert result.efg_pct == pytest.approx(0.40)


# ---------------------------------------------------------------------------
# Defensive Adjustment
# ---------------------------------------------------------------------------


class TestApplyDefensiveAdjustment:
    def test_no_adjustment_when_avg_data_missing(self):
        """If league avg data is absent, raw factors pass through unchanged."""
        raw = FourFactors(efg_pct=0.55, tov_pct=0.14, orb_pct=0.25, ftr=0.28)
        result = apply_defensive_adjustment(
            raw,
            opp_def_efg=0.48,
            opp_def_tov=0.13,
            opp_def_orb=0.24,
            opp_def_ftr=0.27,
            league_avg_efg=None,
            league_avg_tov=None,
            league_avg_orb=None,
            league_avg_ftr=None,
        )
        assert result.efg_pct == pytest.approx(0.55)

    def test_strong_defense_reduces_efg(self):
        """Opponent allows 5% less eFG% than league avg → prediction is reduced."""
        raw = FourFactors(efg_pct=0.55, tov_pct=0.14, orb_pct=0.25, ftr=0.28)
        result = apply_defensive_adjustment(
            raw,
            opp_def_efg=0.47,  # 5% below league avg
            opp_def_tov=0.13,
            opp_def_orb=0.24,
            opp_def_ftr=0.27,
            league_avg_efg=0.52,
            league_avg_tov=0.13,
            league_avg_orb=0.24,
            league_avg_ftr=0.27,
            blend_ratio=0.5,
        )
        assert result.efg_pct < raw.efg_pct

    def test_blend_ratio_zero_passthrough(self):
        """blend_ratio=0.0 means defensive adjustment has no effect."""
        raw = FourFactors(efg_pct=0.55, tov_pct=0.14, orb_pct=0.25, ftr=0.28)
        result = apply_defensive_adjustment(
            raw,
            opp_def_efg=0.40,
            opp_def_tov=0.10,
            opp_def_orb=0.20,
            opp_def_ftr=0.20,
            league_avg_efg=0.52,
            league_avg_tov=0.13,
            league_avg_orb=0.24,
            league_avg_ftr=0.27,
            blend_ratio=0.0,
        )
        assert result.efg_pct == pytest.approx(raw.efg_pct)
