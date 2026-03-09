"""
Database schema initialization and config seeding.

Runs create_all() to bootstrap tables and seeds the config table with
default values from Settings on first startup.
"""

import logging
from sqlalchemy.orm import Session

from backend.db.base import Base, engine, SessionLocal
from backend.config import settings

logger = logging.getLogger(__name__)


def init_db() -> None:
    """
    Create all tables and seed default config values.

    Safe to call multiple times — uses IF NOT EXISTS semantics via create_all.
    """
    # Import models so they're registered on Base.metadata
    import backend.db.models  # noqa: F401

    logger.info("Initializing database schema...")
    Base.metadata.create_all(bind=engine)
    logger.info("Tables created/verified.")

    with SessionLocal() as db:
        _seed_config(db)


def _seed_config(db: Session) -> None:
    """
    Insert default config values if they don't already exist.

    Args:
        db: Active database session.
    """
    from backend.db.models import Config

    defaults = {
        "rolling_n": str(settings.default_rolling_n),
        "weight_efg": str(settings.default_weight_efg),
        "weight_tov": str(settings.default_weight_tov),
        "weight_orb": str(settings.default_weight_orb),
        "weight_ftr": str(settings.default_weight_ftr),
        "logistic_k": str(settings.default_logistic_k),
        "home_advantage": str(settings.default_home_advantage),
        "def_blend_ratio": str(settings.default_def_blend_ratio),
        "ollama_model": settings.ollama_model,
        "nba_season": settings.nba_season,
    }

    for key, value in defaults.items():
        existing = db.query(Config).filter_by(key=key).first()
        if not existing:
            db.add(Config(key=key, value=value))
            logger.debug("Seeded config key: %s = %s", key, value)

    db.commit()
    logger.info("Config table seeded with %d defaults.", len(defaults))


def get_config_value(db: Session, key: str, default: str | None = None) -> str | None:
    """
    Retrieve a config value by key.

    Args:
        db: Active database session.
        key: Config key name.
        default: Value to return if key is not found.

    Returns:
        str | None: The config value, or default if not found.
    """
    from backend.db.models import Config

    row = db.query(Config).filter_by(key=key).first()
    return row.value if row else default


def set_config_value(db: Session, key: str, value: str) -> None:
    """
    Upsert a config key-value pair.

    Args:
        db: Active database session.
        key: Config key name.
        value: Value to store (always stored as string).
    """
    from backend.db.models import Config

    row = db.query(Config).filter_by(key=key).first()
    if row:
        row.value = value
    else:
        db.add(Config(key=key, value=value))
    db.commit()
