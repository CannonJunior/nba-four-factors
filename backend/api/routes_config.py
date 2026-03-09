"""
API routes for application configuration management.
"""

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.api.schemas import ConfigResponse, ConfigUpdateRequest
from backend.db.base import get_db
from backend.db.migrations import get_config_value, set_config_value

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/config", tags=["config"])


def _load_config(db: Session) -> ConfigResponse:
    """
    Load all config values from the database.

    Args:
        db: Active database session.

    Returns:
        ConfigResponse: Current configuration state.
    """
    return ConfigResponse(
        rolling_n=int(get_config_value(db, "rolling_n") or 10),
        weight_efg=float(get_config_value(db, "weight_efg") or 0.40),
        weight_tov=float(get_config_value(db, "weight_tov") or 0.25),
        weight_orb=float(get_config_value(db, "weight_orb") or 0.20),
        weight_ftr=float(get_config_value(db, "weight_ftr") or 0.15),
        logistic_k=float(get_config_value(db, "logistic_k") or 10.0),
        home_advantage=float(get_config_value(db, "home_advantage") or 0.02),
        def_blend_ratio=float(get_config_value(db, "def_blend_ratio") or 0.50),
        ollama_model=get_config_value(db, "ollama_model") or "llama3.2:3b",
        nba_season=get_config_value(db, "nba_season") or "2025-26",
    )


@router.get("", response_model=ConfigResponse)
def get_config(db: Session = Depends(get_db)) -> ConfigResponse:
    """Return all current configuration values."""
    return _load_config(db)


@router.put("", response_model=ConfigResponse)
def update_config(
    request: ConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> ConfigResponse:
    """
    Update configuration values.

    Any omitted field retains its current value.
    """
    update_map = {
        "rolling_n": request.rolling_n,
        "weight_efg": request.weight_efg,
        "weight_tov": request.weight_tov,
        "weight_orb": request.weight_orb,
        "weight_ftr": request.weight_ftr,
        "logistic_k": request.logistic_k,
        "home_advantage": request.home_advantage,
        "def_blend_ratio": request.def_blend_ratio,
        "ollama_model": request.ollama_model,
    }
    for key, value in update_map.items():
        if value is not None:
            set_config_value(db, key, str(value))
            logger.info("Config updated: %s = %s", key, value)

    return _load_config(db)
