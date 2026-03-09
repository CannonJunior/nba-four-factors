"""
Weight tuning via grid search over factor weight combinations.

Searches the space of valid weight combinations (step size 0.05, summing to 1.0)
and finds the combination that minimizes Brier score on completed games.
"""

import logging
from datetime import date
from itertools import product
from typing import Optional

from sqlalchemy.orm import Session

from backend.factors.formulas import FactorWeights

logger = logging.getLogger(__name__)

# Step size for grid search over weights (0.05 → 1771 valid combinations)
WEIGHT_STEP = 0.05


def _generate_valid_weights(step: float = WEIGHT_STEP) -> list[FactorWeights]:
    """
    Generate all valid weight combinations summing to 1.0 (±tolerance).

    Args:
        step: Increment between weight values.

    Returns:
        list[FactorWeights]: All valid weight combinations.
    """
    increments = [round(i * step, 10) for i in range(int(1 / step) + 1)]
    valid = []
    for efg, tov, orb in product(increments, repeat=3):
        ftr = round(1.0 - efg - tov - orb, 10)
        if 0.0 <= ftr <= 1.0 and abs(efg + tov + orb + ftr - 1.0) < 0.001:
            try:
                valid.append(FactorWeights(efg=efg, tov=tov, orb=orb, ftr=ftr))
            except ValueError:
                pass  # FactorWeights validator will catch any edge cases
    return valid


def _brier_score_for_weights(
    rows: list,
    weights: FactorWeights,
) -> float:
    """
    Compute Brier score for a specific weight combination on historical data.

    Re-computes composite scores and win probabilities from stored factor values
    rather than re-running the full prediction pipeline.

    Args:
        rows: List of (Game, GamePrediction, GameActuals) tuples.
        weights: Factor weights to evaluate.

    Returns:
        float: Brier score (lower = better). Returns 1.0 on error.
    """
    from backend.factors.formulas import FourFactors, composite_score, win_probability

    if not rows:
        return 1.0

    brier_sum = 0.0
    n = 0

    for game, pred, actuals in rows:
        if pred.home_efg_pct is None or pred.away_efg_pct is None:
            continue
        if actuals.actual_winner is None:
            continue

        home_factors = FourFactors(
            efg_pct=pred.home_efg_pct,
            tov_pct=pred.home_tov_pct,
            orb_pct=pred.home_orb_pct,
            ftr=pred.home_ftr,
        )
        away_factors = FourFactors(
            efg_pct=pred.away_efg_pct,
            tov_pct=pred.away_tov_pct,
            orb_pct=pred.away_orb_pct,
            ftr=pred.away_ftr,
        )

        home_comp = composite_score(home_factors, weights)
        away_comp = composite_score(away_factors, weights)

        if home_comp is None or away_comp is None:
            continue

        wp = win_probability(home_comp, away_comp)
        actual_home_won = 1.0 if actuals.actual_winner == "home" else 0.0
        brier_sum += (wp - actual_home_won) ** 2
        n += 1

    return brier_sum / n if n > 0 else 1.0


def find_optimal_weights(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
) -> dict:
    """
    Grid-search for the weight combination minimizing Brier score.

    Args:
        db: Active database session.
        date_from: Start of evaluation period.
        date_to: End of evaluation period.

    Returns:
        dict with keys: optimal_weights (FactorWeights), best_brier_score, iterations_evaluated.
    """
    from backend.db.models import Game, GamePrediction, GameActuals

    if date_to is None:
        date_to = date.today()
    if date_from is None:
        date_from = date(2026, 3, 1)

    rows = (
        db.query(Game, GamePrediction, GameActuals)
        .join(GamePrediction, GamePrediction.game_id == Game.game_id)
        .join(GameActuals, GameActuals.game_id == Game.game_id)
        .filter(
            Game.status == "final",
            Game.game_date >= date_from,
            Game.game_date <= date_to,
        )
        .all()
    )

    if len(rows) < 5:
        logger.warning(
            "Only %d games available for optimization; results may not be meaningful.",
            len(rows),
        )

    all_weights = _generate_valid_weights()
    best_weights = FactorWeights()  # Default: 40/25/20/15
    best_score = _brier_score_for_weights(rows, best_weights)

    logger.info("Starting grid search over %d weight combinations...", len(all_weights))

    for weights in all_weights:
        score = _brier_score_for_weights(rows, weights)
        if score < best_score:
            best_score = score
            best_weights = weights

    logger.info(
        "Optimal weights: efg=%.2f tov=%.2f orb=%.2f ftr=%.2f (Brier=%.4f)",
        best_weights.efg,
        best_weights.tov,
        best_weights.orb,
        best_weights.ftr,
        best_score,
    )

    return {
        "optimal_weights": best_weights,
        "best_brier_score": best_score,
        "iterations_evaluated": len(all_weights),
    }
