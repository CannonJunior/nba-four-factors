"""
API routes for game listing and schedule management.
"""

import logging
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.schemas import GameSummary, GameRefreshRequest, TeamSchema
from backend.db.base import get_db
from backend.db.models import Game, GamePrediction, Team

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/games", tags=["games"])


def _game_to_summary(game: Game, prediction: GamePrediction | None = None) -> GameSummary:
    """
    Convert a Game ORM object to a GameSummary response.

    Args:
        game: Game ORM object with home_team and away_team populated.
        prediction: Optional stored prediction for this game.

    Returns:
        GameSummary: Serializable response object.
    """
    return GameSummary(
        game_id=game.game_id,
        game_date=game.game_date,
        home_team=TeamSchema.model_validate(game.home_team),
        away_team=TeamSchema.model_validate(game.away_team),
        status=game.status,
        home_score=game.home_score,
        away_score=game.away_score,
        season=game.season,
        predicted_winner=prediction.predicted_winner if prediction else None,
        win_probability_home=prediction.win_probability_home if prediction else None,
    )


@router.get("", response_model=list[GameSummary])
def list_games(
    date_from: str | None = Query(None, description="Start date YYYY-MM-DD"),
    date_to: str | None = Query(None, description="End date YYYY-MM-DD"),
    status: str | None = Query(None, description="scheduled|in_progress|final"),
    team_id: int | None = Query(None, description="Filter by internal team PK"),
    db: Session = Depends(get_db),
) -> list[GameSummary]:
    """
    List NBA games with optional date and status filters.

    Defaults to showing games in the current week if no dates are provided.
    """
    query = db.query(Game)

    if date_from:
        try:
            start = date.fromisoformat(date_from)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_from: {date_from}")
        query = query.filter(Game.game_date >= start)
    else:
        # Default: last 7 days + next 7 days
        query = query.filter(Game.game_date >= date.today() - timedelta(days=7))

    if date_to:
        try:
            end = date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date_to: {date_to}")
        query = query.filter(Game.game_date <= end)
    else:
        query = query.filter(Game.game_date <= date.today() + timedelta(days=7))

    if status:
        query = query.filter(Game.status == status)

    if team_id:
        query = query.filter(
            (Game.home_team_id == team_id) | (Game.away_team_id == team_id)
        )

    games = query.order_by(Game.game_date.asc()).all()

    results = []
    for game in games:
        prediction = db.query(GamePrediction).filter_by(game_id=game.game_id).first()
        results.append(_game_to_summary(game, prediction))

    return results


@router.get("/{game_id}", response_model=GameSummary)
def get_game(game_id: str, db: Session = Depends(get_db)) -> GameSummary:
    """Retrieve a single game by its nba_api game ID."""
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")
    prediction = db.query(GamePrediction).filter_by(game_id=game_id).first()
    return _game_to_summary(game, prediction)


@router.post("/refresh")
def refresh_games(
    request: GameRefreshRequest,
    db: Session = Depends(get_db),
) -> dict:
    """
    Trigger a full data pipeline refresh for a date range.

    Steps (in order):
    1. Bootstrap teams (if missing).
    2. Fetch game schedule and mark completed games "final" via score detection.
    3. Bootstrap players (if missing) — required before box score storage.
    4. Fetch box scores for all final games without stored team stats.
       This populates both team_game_stats (for actuals) and player_game_logs
       (for rolling-window predictions).
    5. Create player availability rows for every game (all players default
       to available; user can toggle in the UI).
    6. Compute actual Four Factors for all final games with box score data.

    Returns a summary dict with counts for each step.
    """
    from backend.db.models import Player
    from backend.ingestion.team_ingestion import bootstrap_teams
    from backend.ingestion.game_ingestion import (
        fetch_games_for_range,
        fetch_all_completed_box_scores,
    )
    from backend.ingestion.player_ingestion import (
        bootstrap_players,
        ensure_player_availability_rows,
    )
    from backend.factors.actuals import compute_all_game_actuals

    result: dict = {
        "date_from": request.date_from,
        "date_to": request.date_to,
        "new_games": 0,
        "players_bootstrapped": 0,
        "box_scores_fetched": 0,
        "actuals_computed": 0,
        "predictions_computed": 0,
    }

    # 1. Teams
    if db.query(Team).count() == 0:
        bootstrap_teams(db)

    # 2. Game schedule (status fixed by score detection in game_ingestion)
    try:
        result["new_games"] = fetch_games_for_range(
            db,
            date_from=request.date_from,
            date_to=request.date_to,
            season=request.season,
        )
    except Exception as exc:
        logger.error("Game refresh failed: %s", exc)
        raise HTTPException(status_code=502, detail=f"NBA API error: {exc}")

    # 3. Players — needed before box score rows can be linked to player records
    player_count = db.query(Player).count()
    if player_count == 0:
        try:
            result["players_bootstrapped"] = bootstrap_players(db)
        except Exception as exc:
            logger.warning("Player bootstrap failed: %s", exc)

    # 4. Box scores — populates team_game_stats AND player_game_logs
    try:
        result["box_scores_fetched"] = fetch_all_completed_box_scores(db)
    except Exception as exc:
        logger.warning("Box score fetch failed: %s", exc)

    # 5. Availability rows for every game (default all players available)
    games = db.query(Game).all()
    for game in games:
        try:
            ensure_player_availability_rows(
                db,
                game_id=game.game_id,
                home_team_id=game.home_team_id,
                away_team_id=game.away_team_id,
            )
        except Exception as exc:
            logger.debug("Availability rows failed for game %s: %s", game.game_id, exc)

    # 6. Actuals
    try:
        result["actuals_computed"] = compute_all_game_actuals(db)
    except Exception as exc:
        logger.warning("Actuals computation failed: %s", exc)

    # 7. Pre-compute predictions for all games
    result["predictions_computed"] = _compute_all_predictions(db)

    return result


@router.post("/predict-all")
def predict_all_games(db: Session = Depends(get_db)) -> dict:
    """
    Pre-compute and store predictions for every game in the database.

    Useful after a data refresh to populate the assessment tab without
    requiring the user to click each game individually.
    """
    count = _compute_all_predictions(db)
    return {"predictions_computed": count}


def _compute_all_predictions(db: Session) -> int:
    """
    Compute and store predictions for all games using current config values.

    Args:
        db: Active database session.

    Returns:
        int: Number of predictions successfully computed.
    """
    from backend.db.migrations import get_config_value
    from backend.factors.formulas import FactorWeights
    from backend.factors.team_prediction import predict_game

    rolling_n = int(get_config_value(db, "rolling_n") or 10)
    weights = FactorWeights(
        efg=float(get_config_value(db, "weight_efg") or 0.40),
        tov=float(get_config_value(db, "weight_tov") or 0.25),
        orb=float(get_config_value(db, "weight_orb") or 0.20),
        ftr=float(get_config_value(db, "weight_ftr") or 0.15),
    )
    logistic_k = float(get_config_value(db, "logistic_k") or 10.0)
    home_adv = float(get_config_value(db, "home_advantage") or 0.02)
    def_blend = float(get_config_value(db, "def_blend_ratio") or 0.50)

    games = db.query(Game).order_by(Game.game_date.asc()).all()
    count = 0
    for game in games:
        try:
            predict_game(
                db,
                game,
                rolling_n=rolling_n,
                weights=weights,
                logistic_k=logistic_k,
                home_advantage=home_adv,
                def_blend_ratio=def_blend,
                store_result=True,
            )
            count += 1
        except Exception as exc:
            logger.warning("Prediction failed for game %s: %s", game.game_id, exc)

    logger.info("Pre-computed predictions for %d/%d games.", count, len(games))
    return count
