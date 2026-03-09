"""
Build database-backed RAG context for chat queries.

Extracts relevant game data from the database and formats it into
a concise context string for injection into the Ollama system prompt.
"""

import logging
from typing import Optional

from sqlalchemy.orm import Session

from backend.chat.prompts import (
    GAME_CONTEXT_TEMPLATE,
    ACTUALS_TEMPLATE,
)

logger = logging.getLogger(__name__)


def build_game_context(db: Session, game_id: str) -> Optional[str]:
    """
    Build a formatted context string for a specific game.

    Args:
        db: Active database session.
        game_id: The game's nba_api ID.

    Returns:
        str | None: Formatted context string, or None if game not found.
    """
    from backend.db.models import Game, GamePrediction, GameActuals

    game = db.query(Game).filter_by(game_id=game_id).first()
    if not game:
        return None

    pred = db.query(GamePrediction).filter_by(game_id=game_id).first()
    if not pred:
        return None

    actuals = db.query(GameActuals).filter_by(game_id=game_id).first()

    score_line = ""
    if game.home_score is not None and game.away_score is not None:
        score_line = f"Score: {game.home_team.abbreviation} {game.home_score} - {game.away_score} {game.away_team.abbreviation}"

    actuals_section = ""
    if actuals:
        actuals_section = ACTUALS_TEMPLATE.format(
            home_team=game.home_team.abbreviation,
            away_team=game.away_team.abbreviation,
            home_efg=actuals.home_efg_pct or 0,
            home_tov=actuals.home_tov_pct or 0,
            home_orb=actuals.home_orb_pct or 0,
            home_ftr=actuals.home_ftr or 0,
            away_efg=actuals.away_efg_pct or 0,
            away_tov=actuals.away_tov_pct or 0,
            away_orb=actuals.away_orb_pct or 0,
            away_ftr=actuals.away_ftr or 0,
            actual_winner=actuals.actual_winner or "unknown",
            home_score=game.home_score or 0,
            away_score=game.away_score or 0,
        )

    return GAME_CONTEXT_TEMPLATE.format(
        game_id=game_id,
        game_date=game.game_date.isoformat(),
        home_team=game.home_team.abbreviation,
        away_team=game.away_team.abbreviation,
        status=game.status,
        score_line=score_line,
        home_efg=pred.home_efg_pct or 0,
        home_tov=pred.home_tov_pct or 0,
        home_orb=pred.home_orb_pct or 0,
        home_ftr=pred.home_ftr or 0,
        away_efg=pred.away_efg_pct or 0,
        away_tov=pred.away_tov_pct or 0,
        away_orb=pred.away_orb_pct or 0,
        away_ftr=pred.away_ftr or 0,
        predicted_winner=pred.predicted_winner or "unknown",
        win_prob=pred.win_probability_home or 0.5,
        actuals_section=actuals_section,
    )


def build_general_context(db: Session) -> str:
    """
    Build a brief general context about the current dataset.

    Args:
        db: Active database session.

    Returns:
        str: Summary of available data.
    """
    from backend.db.models import Game

    total_games = db.query(Game).count()
    completed_games = db.query(Game).filter_by(status="final").count()
    scheduled_games = db.query(Game).filter_by(status="scheduled").count()

    return (
        f"--- Dataset Summary ---\n"
        f"Season: 2025-26 (March 2026 focus)\n"
        f"Total games tracked: {total_games}\n"
        f"Completed games: {completed_games}\n"
        f"Upcoming games: {scheduled_games}\n"
        f"---"
    )
