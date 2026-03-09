"""
Model assessment metrics — error measures and calibration analysis.

All metrics are computed over completed games that have both a stored
prediction and actual Four Factors values.
"""

import logging
import math
from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session

from backend.db.models import Game, GamePrediction, GameActuals

logger = logging.getLogger(__name__)

# Minimum games needed to compute meaningful metrics
MIN_GAMES_FOR_METRICS = 5


@dataclass
class FactorErrors:
    """Error statistics for a single Four Factor."""

    mae: float
    rmse: float
    bias: float  # Positive = over-predicted, negative = under-predicted


@dataclass
class AssessmentMetrics:
    """Full model assessment results."""

    games_evaluated: int
    date_range_start: date
    date_range_end: date
    rolling_n: int
    win_accuracy: float
    brier_score: float
    log_loss: float
    per_factor: dict[str, FactorErrors]  # keys: efg_pct, tov_pct, orb_pct, ftr
    composite_pearson_r: Optional[float]
    calibration: list[dict]


def _mae(predictions: list[float], actuals: list[float]) -> float:
    """Mean Absolute Error."""
    if not predictions:
        return 0.0
    return sum(abs(p - a) for p, a in zip(predictions, actuals)) / len(predictions)


def _rmse(predictions: list[float], actuals: list[float]) -> float:
    """Root Mean Squared Error."""
    if not predictions:
        return 0.0
    mse = sum((p - a) ** 2 for p, a in zip(predictions, actuals)) / len(predictions)
    return math.sqrt(mse)


def _bias(predictions: list[float], actuals: list[float]) -> float:
    """Mean signed error (positive = over-prediction)."""
    if not predictions:
        return 0.0
    return sum(p - a for p, a in zip(predictions, actuals)) / len(predictions)


def _safe_log(x: float) -> float:
    """Log clamped to avoid log(0)."""
    return math.log(max(x, 1e-9))


def compute_metrics(
    db: Session,
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    rolling_n: int = 10,
) -> Optional[AssessmentMetrics]:
    """
    Compute all assessment metrics over completed games in a date range.

    Args:
        db: Active database session.
        date_from: Start date filter (inclusive). Defaults to all history.
        date_to: End date filter (inclusive). Defaults to today.
        rolling_n: Rolling window used in predictions to filter by.

    Returns:
        AssessmentMetrics | None: Computed metrics, or None if insufficient data.
    """
    if date_to is None:
        date_to = date.today()
    if date_from is None:
        date_from = date(2026, 3, 1)

    # Load completed games with both a prediction and actuals
    query = (
        db.query(Game, GamePrediction, GameActuals)
        .join(GamePrediction, GamePrediction.game_id == Game.game_id)
        .join(GameActuals, GameActuals.game_id == Game.game_id)
        .filter(
            Game.status == "final",
            Game.game_date >= date_from,
            Game.game_date <= date_to,
        )
    )
    rows = query.all()

    if len(rows) < MIN_GAMES_FOR_METRICS:
        logger.info("Only %d games found; need %d for metrics.", len(rows), MIN_GAMES_FOR_METRICS)
        return None

    # Collect data for each metric
    home_correct = 0
    brier_sum = 0.0
    log_loss_sum = 0.0

    factor_data: dict[str, tuple[list[float], list[float]]] = {
        "efg_pct": ([], []),
        "tov_pct": ([], []),
        "orb_pct": ([], []),
        "ftr": ([], []),
    }
    comp_pred_diffs = []
    actual_point_diffs = []

    for game, pred, actuals in rows:
        # Win accuracy and Brier score
        actual_home_won = 1.0 if actuals.actual_winner == "home" else 0.0
        predicted_home_won = 1.0 if pred.predicted_winner == "home" else 0.0
        if predicted_home_won == actual_home_won:
            home_correct += 1

        wp = pred.win_probability_home or 0.5
        wp = max(1e-9, min(1 - 1e-9, wp))  # Clamp for log-loss
        brier_sum += (wp - actual_home_won) ** 2
        log_loss_sum += -(
            actual_home_won * _safe_log(wp)
            + (1 - actual_home_won) * _safe_log(1 - wp)
        )

        # Per-factor errors — home team
        _add_factor_pair(factor_data, "efg_pct", pred.home_efg_pct, actuals.home_efg_pct)
        _add_factor_pair(factor_data, "tov_pct", pred.home_tov_pct, actuals.home_tov_pct)
        _add_factor_pair(factor_data, "orb_pct", pred.home_orb_pct, actuals.home_orb_pct)
        _add_factor_pair(factor_data, "ftr", pred.home_ftr, actuals.home_ftr)

        # Per-factor errors — away team
        _add_factor_pair(factor_data, "efg_pct", pred.away_efg_pct, actuals.away_efg_pct)
        _add_factor_pair(factor_data, "tov_pct", pred.away_tov_pct, actuals.away_tov_pct)
        _add_factor_pair(factor_data, "orb_pct", pred.away_orb_pct, actuals.away_orb_pct)
        _add_factor_pair(factor_data, "ftr", pred.away_ftr, actuals.away_ftr)

        # Composite differential (for correlation with actual point diff)
        if pred.home_composite is not None and pred.away_composite is not None:
            comp_pred_diffs.append(pred.home_composite - pred.away_composite)
            if game.home_score is not None and game.away_score is not None:
                actual_point_diffs.append(game.home_score - game.away_score)

    n = len(rows)
    per_factor_metrics = {}
    for factor_name, (preds, acts) in factor_data.items():
        per_factor_metrics[factor_name] = FactorErrors(
            mae=_mae(preds, acts),
            rmse=_rmse(preds, acts),
            bias=_bias(preds, acts),
        )

    # Pearson R between composite differential and actual point differential
    pearson_r = None
    if len(comp_pred_diffs) > 2 and len(comp_pred_diffs) == len(actual_point_diffs):
        pearson_r = _pearson_r(comp_pred_diffs, actual_point_diffs)

    calibration = _compute_calibration(rows)

    return AssessmentMetrics(
        games_evaluated=n,
        date_range_start=date_from,
        date_range_end=date_to,
        rolling_n=rolling_n,
        win_accuracy=home_correct / n,
        brier_score=brier_sum / n,
        log_loss=log_loss_sum / n,
        per_factor=per_factor_metrics,
        composite_pearson_r=pearson_r,
        calibration=calibration,
    )


def _add_factor_pair(
    data: dict,
    key: str,
    pred_val: Optional[float],
    actual_val: Optional[float],
) -> None:
    """Append a prediction-actual pair if both values are non-None."""
    if pred_val is not None and actual_val is not None:
        data[key][0].append(pred_val)
        data[key][1].append(actual_val)


def _pearson_r(x: list[float], y: list[float]) -> float:
    """
    Compute Pearson correlation coefficient between two lists.

    Args:
        x: First list of values.
        y: Second list of values.

    Returns:
        float: Pearson R in [-1, 1], or 0.0 if computation fails.
    """
    n = len(x)
    if n < 3:
        return 0.0
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    cov = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y))
    std_x = math.sqrt(sum((xi - mean_x) ** 2 for xi in x))
    std_y = math.sqrt(sum((yi - mean_y) ** 2 for yi in y))
    if std_x == 0 or std_y == 0:
        return 0.0
    return cov / (std_x * std_y)


def _compute_calibration(rows: list) -> list[dict]:
    """
    Compute calibration data: 10 bins of predicted prob vs actual win rate.

    Args:
        rows: List of (Game, GamePrediction, GameActuals) tuples.

    Returns:
        list[dict]: One entry per bin with bin bounds, predicted rate, actual rate, count.
    """
    bins = [(i / 10, (i + 1) / 10) for i in range(10)]
    calibration = []

    for low, high in bins:
        in_bin = [
            (pred.win_probability_home, 1.0 if actuals.actual_winner == "home" else 0.0)
            for _, pred, actuals in rows
            if pred.win_probability_home is not None
            and low <= pred.win_probability_home < high
        ]
        if not in_bin:
            continue
        mean_pred = sum(p for p, _ in in_bin) / len(in_bin)
        actual_rate = sum(a for _, a in in_bin) / len(in_bin)
        calibration.append({
            "bin_low": low,
            "bin_high": high,
            "predicted_rate": mean_pred,
            "actual_rate": actual_rate,
            "count": len(in_bin),
        })

    return calibration
