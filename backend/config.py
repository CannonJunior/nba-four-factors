"""
Application configuration loaded from environment variables via pydantic-settings.

All configuration values are read from .env — nothing is hardcoded.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings.

    All fields map to environment variables (case-insensitive).
    Defaults are provided only where a value makes sense without .env.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Server
    port: int = 8986
    host: str = "0.0.0.0"
    debug: bool = False

    # Database
    database_url: str = "sqlite:///./data/nba_four_factors.db"

    # NBA API
    nba_api_rate_limit_ms: int = 600
    nba_api_max_retries: int = 3

    # Prediction defaults (seed the config table on first run)
    default_rolling_n: int = 10
    default_weight_efg: float = 0.40
    default_weight_tov: float = 0.25
    default_weight_orb: float = 0.20
    default_weight_ftr: float = 0.15
    default_logistic_k: float = 10.0
    default_home_advantage: float = 0.02
    default_def_blend_ratio: float = 0.50

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2:3b"
    ollama_timeout_sec: int = 60

    # Season
    nba_season: str = "2025-26"
    nba_season_id: str = "22025"


# Singleton instance used throughout the application
settings = Settings()
