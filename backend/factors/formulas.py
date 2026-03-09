"""
Pure Four Factors formula functions.

No database access, no I/O — only math. All other modules in the factors/
package call these functions to ensure a single source of truth for the formulas.

Reference: Dean Oliver's "Basketball on Paper" (2004)
"""

import math
from dataclasses import dataclass
from typing import Optional


@dataclass
class FourFactors:
    """
    Container for a team's or player's Four Factors values.

    Fields are Optional because a player may lack sufficient data to compute
    a particular factor (e.g., zero FGA means eFG% cannot be defined).
    """

    efg_pct: Optional[float]  # Effective field goal percentage
    tov_pct: Optional[float]  # Turnover percentage (lower = better)
    orb_pct: Optional[float]  # Offensive rebound percentage
    ftr: Optional[float]  # Free throw rate


@dataclass
class FactorWeights:
    """
    Weights for the four factors in the composite score.

    Must sum to 1.0. Validated on construction.
    """

    efg: float = 0.40
    tov: float = 0.25
    orb: float = 0.20
    ftr: float = 0.15

    def __post_init__(self) -> None:
        """Raise ValueError if weights don't sum to 1.0 (±0.001 tolerance)."""
        total = self.efg + self.tov + self.orb + self.ftr
        if abs(total - 1.0) > 0.001:
            raise ValueError(
                f"Factor weights must sum to 1.0, got {total:.4f}. "
                f"(efg={self.efg}, tov={self.tov}, orb={self.orb}, ftr={self.ftr})"
            )


def efg_pct(fgm: int, fg3m: int, fga: int) -> Optional[float]:
    """
    Compute effective field goal percentage.

    Adjusts for the extra value of three-point shots by counting each
    made three-pointer as 1.5 field goals.

    Formula: (FGM + 0.5 × FG3M) / FGA

    Args:
        fgm: Field goals made.
        fg3m: Three-pointers made.
        fga: Field goal attempts.

    Returns:
        float | None: eFG% in [0, 1], or None if FGA == 0.
    """
    if fga == 0:
        return None
    return (fgm + 0.5 * fg3m) / fga


def tov_pct(tov: int, fga: int, fta: int) -> Optional[float]:
    """
    Compute turnover percentage.

    Estimates the fraction of possessions that end in a turnover.
    The 0.44 coefficient accounts for the fact that only ~44% of free throw
    attempts actually begin a new possession (the rest are continuation FTs).

    Formula: TOV / (FGA + 0.44 × FTA + TOV)

    Args:
        tov: Turnovers.
        fga: Field goal attempts.
        fta: Free throw attempts.

    Returns:
        float | None: TOV% in [0, 1], or None if denominator is 0.
    """
    denominator = fga + 0.44 * fta + tov
    if denominator == 0:
        return None
    return tov / denominator


def orb_pct(player_oreb: int, opp_dreb: int) -> Optional[float]:
    """
    Compute offensive rebound percentage.

    Represents the fraction of available offensive rebounds that this
    player/team captured.

    Formula: ORB / (ORB + OppDRB)

    Args:
        player_oreb: Offensive rebounds by this player/team.
        opp_dreb: Defensive rebounds by the opposing team in the same sample.

    Returns:
        float | None: ORB% in [0, 1], or None if both values are 0.
    """
    total = player_oreb + opp_dreb
    if total == 0:
        return None
    return player_oreb / total


def free_throw_rate(fta: int, fga: int) -> Optional[float]:
    """
    Compute free throw rate (FTR).

    Measures how often a team gets to the free throw line relative to
    field goal attempts. Higher values indicate more trips to the line.

    Formula: FTA / FGA

    Args:
        fta: Free throw attempts.
        fga: Field goal attempts.

    Returns:
        float | None: FTR (unbounded above 1.0 theoretically), or None if FGA == 0.
    """
    if fga == 0:
        return None
    return fta / fga


def composite_score(factors: FourFactors, weights: FactorWeights) -> Optional[float]:
    """
    Compute the composite Four Factors score for a team.

    Higher = better offensive performance. TOV% is negated because
    turnovers are harmful.

    Formula: w_efg × eFG% − w_tov × TOV% + w_orb × ORB% + w_ftr × FTR

    Args:
        factors: The four factor values.
        weights: The weights for each factor.

    Returns:
        float | None: Composite score, or None if any factor is None.
    """
    if any(
        v is None
        for v in [factors.efg_pct, factors.tov_pct, factors.orb_pct, factors.ftr]
    ):
        return None
    return (
        weights.efg * factors.efg_pct  # type: ignore[operator]
        - weights.tov * factors.tov_pct  # type: ignore[operator]
        + weights.orb * factors.orb_pct  # type: ignore[operator]
        + weights.ftr * factors.ftr  # type: ignore[operator]
    )


def win_probability(
    home_composite: float,
    away_composite: float,
    logistic_k: float = 10.0,
    home_advantage: float = 0.02,
) -> float:
    """
    Estimate home team win probability using a logistic function.

    The logistic steepness k and home court advantage are tunable parameters
    stored in the database config table — not hardcoded here.

    Formula: 1 / (1 + exp(−k × (home − away + home_advantage)))

    Args:
        home_composite: Home team's composite Four Factors score.
        away_composite: Away team's composite Four Factors score.
        logistic_k: Steepness of the logistic curve (default 10.0).
            At k=10, a 0.10 composite differential maps to ~73% win probability.
        home_advantage: Additive home court advantage in composite units (default 0.02).

    Returns:
        float: Probability in [0, 1] that the home team wins.
    """
    differential = home_composite - away_composite + home_advantage
    return 1.0 / (1.0 + math.exp(-logistic_k * differential))


def weighted_average_factors(
    player_factors: list[tuple[FourFactors, float]],
) -> FourFactors:
    """
    Compute a minutes-weighted average of player Four Factors.

    Players with None for a specific factor are excluded from that factor's
    weighted average (denominator is renormalized accordingly).

    Args:
        player_factors: List of (FourFactors, expected_minutes) tuples.
            Players with expected_minutes == 0 are skipped.

    Returns:
        FourFactors: Weighted average factors. A factor is None only if
            no player had a valid value for it.
    """
    if not player_factors:
        return FourFactors(efg_pct=None, tov_pct=None, orb_pct=None, ftr=None)

    def _weighted_avg(field: str) -> Optional[float]:
        """Compute weighted average for one factor field."""
        weighted_sum = 0.0
        total_weight = 0.0
        for factors, minutes in player_factors:
            if minutes <= 0:
                continue
            value = getattr(factors, field)
            if value is not None:
                weighted_sum += value * minutes
                total_weight += minutes
        if total_weight == 0:
            return None
        return weighted_sum / total_weight

    return FourFactors(
        efg_pct=_weighted_avg("efg_pct"),
        tov_pct=_weighted_avg("tov_pct"),
        orb_pct=_weighted_avg("orb_pct"),
        ftr=_weighted_avg("ftr"),
    )


def apply_defensive_adjustment(
    raw_factors: FourFactors,
    opp_def_efg: Optional[float],
    opp_def_tov: Optional[float],
    opp_def_orb: Optional[float],
    opp_def_ftr: Optional[float],
    league_avg_efg: Optional[float],
    league_avg_tov: Optional[float],
    league_avg_orb: Optional[float],
    league_avg_ftr: Optional[float],
    blend_ratio: float = 0.50,
) -> FourFactors:
    """
    Blend raw offensive projection with opponent defensive tendencies.

    For each factor, the adjustment multiplies the raw value by the ratio of
    (opponent's defensive metric / league average defensive metric). This pushes
    the prediction toward what the opponent typically allows.

    blend_ratio controls how much weight to give the defensive adjustment:
    - 0.0 = pure player projection (ignore defense)
    - 1.0 = pure defensive adjustment
    - 0.5 = equal blend (default)

    Args:
        raw_factors: Unadjusted team Four Factors from player projections.
        opp_def_efg: Opponent's eFG% allowed (season avg).
        opp_def_tov: Opponent's TOV% forced (season avg).
        opp_def_orb: Opponent's ORB% allowed (season avg).
        opp_def_ftr: Opponent's FTR allowed (season avg).
        league_avg_efg: League average eFG% allowed.
        league_avg_tov: League average TOV% forced.
        league_avg_orb: League average ORB% allowed.
        league_avg_ftr: League average FTR allowed.
        blend_ratio: Weight of defensive adjustment (0.0–1.0).

    Returns:
        FourFactors: Adjusted factors.
    """

    def _adjust(
        raw: Optional[float],
        opp_def: Optional[float],
        league_avg: Optional[float],
    ) -> Optional[float]:
        """Apply defensive adjustment to a single factor."""
        if raw is None:
            return None
        if opp_def is None or league_avg is None or league_avg == 0:
            return raw  # Can't adjust without opponent/league data
        multiplier = opp_def / league_avg
        adjusted = raw * multiplier
        # Reason: blend avoids over-weighting the defensive adjustment
        # when opponent or league data has high variance
        return raw * (1 - blend_ratio) + adjusted * blend_ratio

    return FourFactors(
        efg_pct=_adjust(raw_factors.efg_pct, opp_def_efg, league_avg_efg),
        tov_pct=_adjust(raw_factors.tov_pct, opp_def_tov, league_avg_tov),
        orb_pct=_adjust(raw_factors.orb_pct, opp_def_orb, league_avg_orb),
        ftr=_adjust(raw_factors.ftr, opp_def_ftr, league_avg_ftr),
    )
