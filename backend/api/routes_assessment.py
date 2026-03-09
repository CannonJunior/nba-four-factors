"""
API routes for model assessment and weight tuning.
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.schemas import (
    AssessmentMetricsResponse,
    FactorErrorMetrics,
    CalibrationBin,
    ResidualPoint,
    WeightsUpdateRequest,
    OptimizeWeightsResponse,
    FactorWeightsSchema,
)
from backend.db.base import get_db
from backend.db.migrations import get_config_value, set_config_value
from backend.assessment.metrics import compute_metrics

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/assessment", tags=["assessment"])


@router.get("/metrics", response_model=AssessmentMetricsResponse)
def get_metrics(
    date_from: str | None = Query(None, description="YYYY-MM-DD"),
    date_to: str | None = Query(None, description="YYYY-MM-DD"),
    rolling_n: int = Query(10, ge=1, le=82),
    db: Session = Depends(get_db),
) -> AssessmentMetricsResponse:
    """
    Retrieve aggregate model assessment metrics for completed games.

    Returns error metrics per factor, win accuracy, Brier score, log-loss,
    composite correlation, and win probability calibration data.
    """
    start = None
    end = None
    if date_from:
        try:
            start = date.fromisoformat(date_from)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_from: {date_from}")
    if date_to:
        try:
            end = date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_to: {date_to}")

    metrics = compute_metrics(db, date_from=start, date_to=end, rolling_n=rolling_n)
    if metrics is None:
        raise HTTPException(
            status_code=404,
            detail="Insufficient data: need at least 5 completed games with predictions and actuals.",
        )

    return AssessmentMetricsResponse(
        games_evaluated=metrics.games_evaluated,
        date_range_start=metrics.date_range_start,
        date_range_end=metrics.date_range_end,
        rolling_n=metrics.rolling_n,
        win_accuracy=metrics.win_accuracy,
        brier_score=metrics.brier_score,
        log_loss=metrics.log_loss,
        per_factor={
            k: FactorErrorMetrics(mae=v.mae, rmse=v.rmse, bias=v.bias)
            for k, v in metrics.per_factor.items()
        },
        composite_pearson_r=metrics.composite_pearson_r,
        calibration=[CalibrationBin(**b) for b in metrics.calibration],
    )


@router.get("/residuals", response_model=list[ResidualPoint])
def get_residuals(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
) -> list[ResidualPoint]:
    """
    Return per-game predicted vs actual data for scatter chart visualization.
    """
    from backend.db.models import Game, GamePrediction, GameActuals

    query = (
        db.query(Game, GamePrediction, GameActuals)
        .join(GamePrediction, GamePrediction.game_id == Game.game_id)
        .join(GameActuals, GameActuals.game_id == Game.game_id)
        .filter(Game.status == "final")
    )
    if date_from:
        try:
            query = query.filter(Game.game_date >= date.fromisoformat(date_from))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_from: {date_from}")
    if date_to:
        try:
            query = query.filter(Game.game_date <= date.fromisoformat(date_to))
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_to: {date_to}")

    rows = query.order_by(Game.game_date.asc()).all()
    results = []

    for game, pred, actuals in rows:
        if pred.home_composite is None or pred.away_composite is None:
            continue
        if game.home_score is None or game.away_score is None:
            continue

        results.append(
            ResidualPoint(
                game_id=game.game_id,
                game_date=game.game_date,
                home_team_abbr=game.home_team.abbreviation,
                away_team_abbr=game.away_team.abbreviation,
                predicted_composite_diff=pred.home_composite - pred.away_composite,
                actual_point_diff=game.home_score - game.away_score,
                predicted_winner=pred.predicted_winner or "home",
                actual_winner=actuals.actual_winner or "home",
                correct=(pred.predicted_winner == actuals.actual_winner),
            )
        )

    return results


@router.put("/weights")
def update_weights(
    request: WeightsUpdateRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Persist new global factor weights to the config table.

    Weights must sum to 1.0 (validated by the request schema).
    """
    w = request.weights
    set_config_value(db, "weight_efg", str(w.efg))
    set_config_value(db, "weight_tov", str(w.tov))
    set_config_value(db, "weight_orb", str(w.orb))
    set_config_value(db, "weight_ftr", str(w.ftr))

    return {
        "message": "Weights updated successfully.",
        "weights": {"efg": w.efg, "tov": w.tov, "orb": w.orb, "ftr": w.ftr},
    }


@router.post("/optimize", response_model=OptimizeWeightsResponse)
def optimize_weights(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: Session = Depends(get_db),
) -> OptimizeWeightsResponse:
    """
    Run grid search to find optimal factor weights minimizing Brier score.

    This is a synchronous blocking operation — expect it to take a few seconds.
    """
    from backend.assessment.tuning import find_optimal_weights

    start = None
    end = None
    if date_from:
        try:
            start = date.fromisoformat(date_from)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_from: {date_from}")
    if date_to:
        try:
            end = date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_to: {date_to}")

    result = find_optimal_weights(db, date_from=start, date_to=end)
    ow = result["optimal_weights"]

    return OptimizeWeightsResponse(
        optimal_weights=FactorWeightsSchema(
            efg=ow.efg,
            tov=ow.tov,
            orb=ow.orb,
            ftr=ow.ftr,
        ),
        best_brier_score=result["best_brier_score"],
        iterations_evaluated=result["iterations_evaluated"],
    )
