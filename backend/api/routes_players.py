"""
API routes for player roster, factors, and availability management.
"""

import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.api.schemas import (
    RosterResponse,
    PlayerFactorsSchema,
    PlayerAvailabilityUpdate,
    FourFactorsSchema,
    TeamSchema,
)
from backend.db.base import get_db
from backend.db.models import (
    Game,
    Player,
    PlayerAvailability,
    PlayerFactorCache,
    Team,
)
from backend.factors.player_factors import (
    compute_player_rolling_factors,
    get_player_rolling_minutes,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["players"])


def _player_to_schema(
    db: Session,
    player: Player,
    availability: PlayerAvailability | None,
    game_date: date,
    rolling_n: int,
) -> PlayerFactorsSchema:
    """
    Build a PlayerFactorsSchema including rolling factors and expected minutes.

    Args:
        db: Active database session.
        player: Player ORM object.
        availability: PlayerAvailability for this game, or None.
        game_date: Date of the game (used as as_of_date for factor computation).
        rolling_n: Rolling window size.

    Returns:
        PlayerFactorsSchema: Fully populated schema.
    """
    is_available = availability.is_available if availability else True
    override_minutes = availability.override_minutes if availability else None

    # Compute expected minutes
    rolling_min = get_player_rolling_minutes(db, player.id, game_date, rolling_n)
    expected_minutes = override_minutes if override_minutes is not None else rolling_min

    # Compute rolling factors
    raw_factors = compute_player_rolling_factors(db, player.id, game_date, rolling_n)

    factors_schema = None
    games_used = None
    if raw_factors:
        factors_schema = FourFactorsSchema(
            efg_pct=raw_factors.efg_pct,
            tov_pct=raw_factors.tov_pct,
            orb_pct=raw_factors.orb_pct,
            ftr=raw_factors.ftr,
        )
        # Look up games_used from cache
        cache_row = (
            db.query(PlayerFactorCache)
            .filter_by(player_id=player.id, as_of_date=game_date, rolling_n=rolling_n)
            .first()
        )
        games_used = cache_row.games_used if cache_row else None

    return PlayerFactorsSchema(
        player_id=player.player_id,
        player_db_id=player.id,
        full_name=player.full_name,
        position=player.position,
        is_available=is_available,
        override_minutes=override_minutes,
        expected_minutes=expected_minutes,
        factors=factors_schema,
        games_used=games_used,
    )


@router.get("/games/{game_id}/roster", response_model=RosterResponse)
def get_game_roster(
    game_id: str,
    rolling_n: int = Query(10, ge=1, le=82),
    db: Session = Depends(get_db),
) -> RosterResponse:
    """
    Return both team rosters for a game with player availability and factors.

    Includes expected minutes (rolling average or manual override) and
    rolling Four Factors for each player.
    """
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

    def build_roster(team_db_id: int) -> list[PlayerFactorsSchema]:
        players = (
            db.query(Player)
            .filter(Player.team_id == team_db_id, Player.is_active == True)  # noqa: E712
            .order_by(Player.full_name)
            .all()
        )
        result = []
        for player in players:
            avail = (
                db.query(PlayerAvailability)
                .filter_by(player_id=player.id, game_id=game_id)
                .first()
            )
            result.append(
                _player_to_schema(db, player, avail, game.game_date, rolling_n)
            )
        return result

    return RosterResponse(
        game_id=game_id,
        home_team=TeamSchema.model_validate(game.home_team),
        away_team=TeamSchema.model_validate(game.away_team),
        home_players=build_roster(game.home_team_id),
        away_players=build_roster(game.away_team_id),
        rolling_n=rolling_n,
    )


@router.put("/games/{game_id}/players/{player_db_id}/availability")
def update_player_availability(
    game_id: str,
    player_db_id: int,
    update: PlayerAvailabilityUpdate,
    db: Session = Depends(get_db),
) -> dict:
    """
    Update player availability and/or expected minutes for a specific game.

    Source "manual" updates are never overwritten by automated injury feeds.
    """
    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        raise HTTPException(status_code=404, detail=f"Game {game_id} not found")

    player = db.query(Player).filter_by(id=player_db_id).first()
    if not player:
        raise HTTPException(status_code=404, detail=f"Player {player_db_id} not found")

    existing = (
        db.query(PlayerAvailability)
        .filter_by(player_id=player_db_id, game_id=game_id)
        .first()
    )
    if existing:
        existing.is_available = update.is_available
        existing.override_minutes = update.override_minutes
        existing.source = update.source
    else:
        db.add(
            PlayerAvailability(
                player_id=player_db_id,
                game_id=game_id,
                is_available=update.is_available,
                override_minutes=update.override_minutes,
                source=update.source,
            )
        )
    db.commit()

    return {
        "game_id": game_id,
        "player_id": player_db_id,
        "player_name": player.full_name,
        "is_available": update.is_available,
        "override_minutes": update.override_minutes,
        "source": update.source,
    }


@router.get("/players/{player_db_id}/factors")
def get_player_factors(
    player_db_id: int,
    rolling_n: int = Query(10, ge=1, le=82),
    as_of_date: str | None = Query(None, description="YYYY-MM-DD"),
    db: Session = Depends(get_db),
) -> dict:
    """
    Compute and return rolling Four Factors for a single player.
    """
    player = db.query(Player).filter_by(id=player_db_id).first()
    if not player:
        raise HTTPException(status_code=404, detail=f"Player {player_db_id} not found")

    target_date = date.today()
    if as_of_date:
        try:
            target_date = date.fromisoformat(as_of_date)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid date: {as_of_date}")

    factors = compute_player_rolling_factors(db, player_db_id, target_date, rolling_n)
    avg_min = get_player_rolling_minutes(db, player_db_id, target_date, rolling_n)

    return {
        "player_id": player.player_id,
        "player_db_id": player_db_id,
        "full_name": player.full_name,
        "as_of_date": target_date.isoformat(),
        "rolling_n": rolling_n,
        "avg_minutes": avg_min,
        "factors": {
            "efg_pct": factors.efg_pct if factors else None,
            "tov_pct": factors.tov_pct if factors else None,
            "orb_pct": factors.orb_pct if factors else None,
            "ftr": factors.ftr if factors else None,
        },
    }
