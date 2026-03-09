"""
NBA Four Factors Prediction App — FastAPI entry point.

Starts the FastAPI application, initializes the database, seeds config,
starts background scheduler jobs, and serves the React SPA in production.

IMPORTANT: All /api/* routes MUST be registered BEFORE the StaticFiles
catch-all mount, or FastAPI will try to serve API requests as files.
"""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.config import settings

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.

    Runs startup tasks (DB init, scheduler) and cleanup on shutdown.
    """
    logger.info("Starting NBA Four Factors app on port %d...", settings.port)

    # Initialize database and seed config
    from backend.db.migrations import init_db
    from backend.db.base import SessionLocal

    init_db()

    # Check Ollama model availability (non-blocking warning)
    try:
        from backend.chat.ollama_client import check_model_available

        if not check_model_available(settings.ollama_model):
            logger.warning(
                "Ollama model '%s' is not available. "
                "Run: ollama pull %s",
                settings.ollama_model,
                settings.ollama_model,
            )
    except Exception as exc:
        logger.warning("Could not check Ollama availability: %s", exc)

    # Start background data refresh scheduler
    from backend.ingestion.scheduler import start_scheduler

    start_scheduler()

    yield

    # Shutdown
    from backend.ingestion.scheduler import stop_scheduler

    stop_scheduler()
    logger.info("Application shut down cleanly.")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.

    Returns:
        FastAPI: Fully configured application instance.
    """
    app = FastAPI(
        title="NBA Four Factors",
        description="Predict NBA game outcomes using Dean Oliver's Four Factors model.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS — allow frontend dev server during development
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # Restrict in production
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- Register all API routes BEFORE static files ---
    from backend.api.routes_games import router as games_router
    from backend.api.routes_players import router as players_router
    from backend.api.routes_predictions import router as predictions_router
    from backend.api.routes_assessment import router as assessment_router
    from backend.api.routes_chat import router as chat_router
    from backend.api.routes_config import router as config_router

    app.include_router(games_router)
    app.include_router(players_router)
    app.include_router(predictions_router)
    app.include_router(assessment_router)
    app.include_router(chat_router)
    app.include_router(config_router)

    # --- Health check ---
    @app.get("/api/health")
    def health() -> dict:
        """Simple health check endpoint."""
        return {"status": "ok", "port": settings.port}

    # --- Serve React SPA (production only) ---
    # Reason: StaticFiles catch-all must come LAST to avoid swallowing API routes.
    static_dir = Path(__file__).parent.parent / "frontend" / "dist"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")
        logger.info("Serving React SPA from %s", static_dir)
    else:
        logger.info(
            "Frontend dist not found at %s. "
            "Run 'cd frontend && npm run build' to serve the UI.",
            static_dir,
        )

    return app


app = create_app()

if __name__ == "__main__":
    # Ensure the data directory exists before starting
    os.makedirs("data", exist_ok=True)

    uvicorn.run(
        "backend.server:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level="debug" if settings.debug else "info",
    )
