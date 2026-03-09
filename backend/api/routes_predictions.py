"""
API routes for game predictions and actuals.
"""

import logging
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.schemas import (
    GamePredictionResponse,
    ActualsResponse,
    FourFactorsSchema,
    FactorWeightsSchema,
    TeamPredictionSchema,
    TeamSchema,
)
from backend.db.base import get_db
from backend.db.models import Game, GamePrediction, GameActuals
from backend.db.migrations import get_config_value
from backend.factors.formulas import FactorWeights
from backend.factors.team_prediction import predict_game

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/predictions", tags=["predictions"])

# Predictions older than this are flagged as stale
STALENESS_THRESHOLD_HOURS = 4


def _prediction_response(
    game: Game,
    pred: GamePrediction,
    db: Session,
) -> GamePredictionResponse:
    """
    Build a GamePredictionResponse from ORM objects.

    Args:
        game: Game ORM object.
        pred: GamePrediction ORM object.
        db: Active database session (unused but available for future extension).

    Returns:
        GamePredictionResponse: Serializable response.
    """
    is_stale = (
        game.status == "scheduled"
        and pred.predicted_at is not None
        and (datetime.utcnow() - pred.predicted_at) > timedelta(hours=STALENESS_THRESHOLD_HOURS)
    )

    return GamePredictionResponse(
        game_id=game.game_id,
        game_date=game.game_date,
        home_team=TeamSchema.model_validate(game.home_team),
        away_team=TeamSchema.model_validate(game.away_team),
        game_status=game.status,
        home=TeamPredictionSchema(
            factors=FourFactorsSchema(
                efg_pct=pred.home_efg_pct,
                tov_pct=pred.home_tov_pct,
                orb_pct=pred.home_orb_pct,
                ftr=pred.home_ftr,
                composite=pred.home_composite,
            ),
            raw_factors=FourFactorsSchema(
                efg_pct=pred.home_efg_pct,
                tov_pct=pred.home_tov_pct,
                orb_pct=pred.home_orb_pct,
                ftr=pred.home_ftr,
                composite=pred.home_composite,
            ),
            composite=pred.home_composite,
            players_included=0,
            total_expected_minutes=0.0,
            minutes_coverage_pct=0.0,
        ),
        away=TeamPredictionSchema(
            factors=FourFactorsSchema(
                efg_pct=pred.away_efg_pct,
                tov_pct=pred.away_tov_pct,
                orb_pct=pred.away_orb_pct,
                ftr=pred.away_ftr,
                composite=pred.away_composite,
            ),
            raw_factors=FourFactorsSchema(
                efg_pct=pred.away_efg_pct,
                tov_pct=pred.away_tov_pct,
                orb_pct=pred.away_orb_pct,
                ftr=pred.away_ftr,
                composite=pred.away_composite,
            ),
            composite=pred.away_composite,
            players_included=0,
            total_expected_minutes=0.0,
            minutes_coverage_pct=0.0,
        ),
        win_probability_home=pred.win_probability_home or 0.5,
        predicted_winner=pred.predicted_winner or "home",
        weights=FactorWeightsSchema(
            efg=pred.weight_efg,
            tov=pred.weight_tov,
            orb=pred.weight_orb,
            ftr=pred.weight_ftr,
        ),
        rolling_n=pred.rolling_n,
        predicted_at=pred.predicted_at,
        staleness_warning=is_stale,
    )


@router.get("/{game_id}", response_model=GamePredictionResponse)
def get_prediction(
    game_id: str,
    rolling_n: int | None = Query(None, ge=1, le=82),
    weight_efg: float | None = Query(None, ge=0, le=1),
    weight_tov: float | None = Query(None, ge=0, le=1),
    weight_orb: float | None = Query(None, ge=0, le=1),
    weight_ftr: float | None = Query(None, ge=0, le=1),
    db: Session = Depends(get_db),
) -> GamePredictionResponse:
    """
    Retrieve the prediction for a game.

    If no stored prediction exists, one is computed on-the-fly.
    Custom weights can be supplied as query parameters for ad-hoc exploration
    without changing the global settings.
    """
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

    # Resolve config values
    cfg_rolling_n = int(get_config_value(db, "rolling_n") or 10)
    effective_rolling_n = rolling_n or cfg_rolling_n

    # Build weights (query params override global config)
    try:
        weights = FactorWeights(
            efg=weight_efg or float(get_config_value(db, "weight_efg") or 0.40),
            tov=weight_tov or float(get_config_value(db, "weight_tov") or 0.25),
            orb=weight_orb or float(get_config_value(db, "weight_orb") or 0.20),
            ftr=weight_ftr or float(get_config_value(db, "weight_ftr") or 0.15),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    logistic_k = float(get_config_value(db, "logistic_k") or 10.0)
    home_adv = float(get_config_value(db, "home_advantage") or 0.02)
    def_blend = float(get_config_value(db, "def_blend_ratio") or 0.50)

    # Check for stored prediction
    stored = db.query(GamePrediction).filter_by(game_id=game_id).first()

    # Recompute if: no stored prediction, or rolling_n differs, or game is upcoming
    needs_compute = (
        stored is None
        or stored.rolling_n != effective_rolling_n
        or game.status == "scheduled"
    )

    if needs_compute:
        try:
            result = predict_game(
                db,
                game,
                rolling_n=effective_rolling_n,
                weights=weights,
                logistic_k=logistic_k,
                home_advantage=home_adv,
                def_blend_ratio=def_blend,
                store_result=True,
            )
            stored = db.query(GamePrediction).filter_by(game_id=game_id).first()
            if stored is None:
                raise HTTPException(status_code=500, detail="Prediction storage failed")
        except HTTPException:
            raise
        except Exception as exc:
            logger.error("Prediction failed for game %s: %s", game_id, exc)
            raise HTTPException(status_code=500, detail=f"Prediction error: {exc}")

    return _prediction_response(game, stored, db)


@router.post("/{game_id}/recalculate", response_model=GamePredictionResponse)
def recalculate_prediction(
    game_id: str,
    rolling_n: int = Query(10, ge=1, le=82),
    db: Session = Depends(get_db),
) -> GamePredictionResponse:
    """
    Force-recompute a prediction, discarding the cached result.

    Useful after changing player availability or minute overrides.
    """
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

    cfg = {
        "weight_efg": float(get_config_value(db, "weight_efg") or 0.40),
        "weight_tov": float(get_config_value(db, "weight_tov") or 0.25),
        "weight_orb": float(get_config_value(db, "weight_orb") or 0.20),
        "weight_ftr": float(get_config_value(db, "weight_ftr") or 0.15),
        "logistic_k": float(get_config_value(db, "logistic_k") or 10.0),
        "home_advantage": float(get_config_value(db, "home_advantage") or 0.02),
        "def_blend_ratio": float(get_config_value(db, "def_blend_ratio") or 0.50),
    }
    weights = FactorWeights(
        efg=cfg["weight_efg"],
        tov=cfg["weight_tov"],
        orb=cfg["weight_orb"],
        ftr=cfg["weight_ftr"],
    )

    try:
        predict_game(
            db,
            game,
            rolling_n=rolling_n,
            weights=weights,
            logistic_k=cfg["logistic_k"],
            home_advantage=cfg["home_advantage"],
            def_blend_ratio=cfg["def_blend_ratio"],
            store_result=True,
        )
    except Exception as exc:
        logger.error("Recalculation failed for %s: %s", game_id, exc)
        raise HTTPException(status_code=500, detail=f"Prediction error: {exc}")

    stored = db.query(GamePrediction).filter_by(game_id=game_id).first()
    return _prediction_response(game, stored, db)


@router.get("/{game_id}/actuals", response_model=ActualsResponse)
def get_actuals(game_id: str, db: Session = Depends(get_db)) -> ActualsResponse:
    """
    Return the actual Four Factors for a completed game.

    Returns 404 if the game is not final or actuals haven't been computed.
    """
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

    if game.status != "final":
        raise HTTPException(
            status_code=400,
            detail=f"Game {game_id} is not final (status: {game.status})",
        )

    actuals = db.query(GameActuals).filter_by(game_id=game_id).first()
    if not actuals:
        # Compute on-the-fly
        from backend.factors.actuals import compute_game_actuals

        actuals = compute_game_actuals(db, game)
        if actuals is None:
            raise HTTPException(
                status_code=404,
                detail=f"Box score data not available for game {game_id}",
            )

    return ActualsResponse(
        game_id=game_id,
        home=FourFactorsSchema(
            efg_pct=actuals.home_efg_pct,
            tov_pct=actuals.home_tov_pct,
            orb_pct=actuals.home_orb_pct,
            ftr=actuals.home_ftr,
            composite=actuals.home_composite,
        ),
        away=FourFactorsSchema(
            efg_pct=actuals.away_efg_pct,
            tov_pct=actuals.away_tov_pct,
            orb_pct=actuals.away_orb_pct,
            ftr=actuals.away_ftr,
            composite=actuals.away_composite,
        ),
        actual_winner=actuals.actual_winner,
        computed_at=actuals.computed_at,
    )
