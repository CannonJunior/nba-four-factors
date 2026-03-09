"""
APScheduler background jobs for automatic data refresh.

Jobs run at configured intervals to keep the database up to date without
manual intervention. All jobs are read-only with respect to user-set manual
overrides (player availability source="manual" is never touched).
"""

import logging
from datetime import date, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

from backend.config import settings

logger = logging.getLogger(__name__)

_scheduler: BackgroundScheduler | None = None


def _get_db_session():
    """
    Create and return a fresh database session for use in scheduler jobs.

    Returns:
        Session: New SQLAlchemy session (caller must close it).
    """
    from backend.db.base import SessionLocal

    return SessionLocal()


def job_refresh_schedule() -> None:
    """
    Refresh the game schedule for the next 14 days.

    Fetches new games and updates status of in-progress/completed games.
    Runs every 4 hours.
    """
    logger.info("[Scheduler] Refreshing game schedule...")
    db = _get_db_session()
    try:
        from backend.ingestion.game_ingestion import fetch_games_for_range

        today = date.today()
        two_weeks = today + timedelta(days=14)
        fetch_games_for_range(
            db,
            date_from=today.strftime("%m/%d/%Y"),
            date_to=two_weeks.strftime("%m/%d/%Y"),
        )
    except Exception as exc:
        logger.error("[Scheduler] Schedule refresh failed: %s", exc)
    finally:
        db.close()


def job_refresh_box_scores() -> None:
    """
    Fetch box scores for recently completed games.

    Checks for games completed in the last 48 hours without stored stats.
    Runs every 6 hours.
    """
    logger.info("[Scheduler] Refreshing box scores...")
    db = _get_db_session()
    try:
        from backend.ingestion.game_ingestion import fetch_all_completed_box_scores

        fetch_all_completed_box_scores(db)
    except Exception as exc:
        logger.error("[Scheduler] Box score refresh failed: %s", exc)
    finally:
        db.close()


def job_refresh_injury_status() -> None:
    """
    Refresh injury/availability status for all upcoming games.

    Reads the game schedule for the next 3 days and updates player
    availability for each game. Does NOT overwrite manual overrides.
    Runs every 4 hours.
    """
    logger.info("[Scheduler] Refreshing injury status...")
    db = _get_db_session()
    try:
        from backend.db.models import Game
        from backend.ingestion.player_ingestion import refresh_injury_status

        today = date.today()
        three_days = today + timedelta(days=3)
        upcoming = (
            db.query(Game)
            .filter(
                Game.status == "scheduled",
                Game.game_date >= today,
                Game.game_date <= three_days,
            )
            .all()
        )
        logger.info("[Scheduler] Refreshing availability for %d upcoming games.", len(upcoming))
        for game in upcoming:
            refresh_injury_status(
                db,
                game.game_id,
                game.home_team_id,
                game.away_team_id,
            )
    except Exception as exc:
        logger.error("[Scheduler] Injury refresh failed: %s", exc)
    finally:
        db.close()


def job_refresh_player_logs() -> None:
    """
    Daily refresh of player game logs for the current season.

    Updates rolling stats used for predictions. Runs once per day at 3am.
    """
    logger.info("[Scheduler] Refreshing player game logs...")
    db = _get_db_session()
    try:
        from backend.ingestion.player_ingestion import fetch_all_player_game_logs

        fetch_all_player_game_logs(db)
    except Exception as exc:
        logger.error("[Scheduler] Player log refresh failed: %s", exc)
    finally:
        db.close()


def start_scheduler() -> None:
    """
    Start all background refresh jobs.

    Should be called once on application startup (FastAPI lifespan).
    """
    global _scheduler
    if _scheduler and _scheduler.running:
        logger.warning("Scheduler already running; skipping start.")
        return

    _scheduler = BackgroundScheduler()

    # Game schedule: every 4 hours
    _scheduler.add_job(
        job_refresh_schedule,
        trigger="interval",
        hours=4,
        id="refresh_schedule",
        replace_existing=True,
    )

    # Box scores: every 6 hours
    _scheduler.add_job(
        job_refresh_box_scores,
        trigger="interval",
        hours=6,
        id="refresh_box_scores",
        replace_existing=True,
    )

    # Injury status: every 4 hours
    _scheduler.add_job(
        job_refresh_injury_status,
        trigger="interval",
        hours=4,
        id="refresh_injuries",
        replace_existing=True,
    )

    # Player game logs: daily at 3am
    _scheduler.add_job(
        job_refresh_player_logs,
        trigger="cron",
        hour=3,
        minute=0,
        id="refresh_player_logs",
        replace_existing=True,
    )

    _scheduler.start()
    logger.info("Background scheduler started with %d jobs.", len(_scheduler.get_jobs()))


def stop_scheduler() -> None:
    """
    Gracefully shut down the background scheduler.

    Should be called on application shutdown (FastAPI lifespan).
    """
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Background scheduler stopped.")
