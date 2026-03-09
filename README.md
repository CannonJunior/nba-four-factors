# NBA Four Factors Prediction App

Predicts NBA game outcomes using Dean Oliver's Four Factors model. Predictions are built from player-level rolling statistics weighted by expected playing time, with adjustments for opponent defense.

**Four Factors weights (default):**
| Factor | Weight | Direction |
|---|---|---|
| eFG% (Shooting) | 40% | Higher = better |
| TOV% (Turnovers) | 25% | Lower = better |
| ORB% (Rebounding) | 20% | Higher = better |
| FTR (Free Throws) | 15% | Higher = better |

---

## Tech Stack

- **Backend**: FastAPI + SQLAlchemy 2.x + SQLite (WAL mode), APScheduler
- **Data**: nba_api (stats.nba.com), 600ms rate limit
- **Frontend**: React + Vite (TypeScript), Tailwind CSS, Recharts, Zustand
- **AI Chat**: Ollama (llama3.2:3b), SSE streaming
- **Tests**: pytest, 59 tests passing
- **Package manager**: uv

---

## Setup

### Prerequisites

- Python 3.11+
- Node.js 18+
- [uv](https://docs.astral.sh/uv/) — `curl -Ls https://astral.sh/uv/install.sh | sh`
- [Ollama](https://ollama.ai) with a model pulled (recommended: `llama3.2:3b`)

### 1. Clone and install Python dependencies

```bash
git clone <repo>
cd nba-four-factors
uv sync
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env as needed — defaults work for local development
```

Key settings in `.env`:
```
PORT=8986
DATABASE_URL=sqlite:///./data/nba_four_factors.db
OLLAMA_MODEL=llama3.2:3b        # or qwen2.5:3b as fallback
DEFAULT_ROLLING_N=10
```

### 3. Pull Ollama model

```bash
ollama pull llama3.2:3b
# Fallback if not available:
# ollama pull qwen2.5:3b
# Then set OLLAMA_MODEL=qwen2.5:3b in .env
```

### 4. Build the frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

### 5. Run the server

```bash
uv run backend/server.py
```

App is available at **http://localhost:8986**

---

## Seeding March 2026 Data

Once the server is running, use the Games tab or call the API directly:

```bash
# Via the UI: Games tab → "Refresh from NBA API" with date range 03/01/2026–03/08/2026

# Or via curl:
curl -X POST http://localhost:8986/api/games/refresh \
  -H "Content-Type: application/json" \
  -d '{"date_from": "03/01/2026", "date_to": "03/08/2026"}'
```

This fetches game schedules and box scores. Player game logs are refreshed automatically by the scheduler (or on first prediction request).

---

## Running Tests

```bash
uv run pytest tests/ -v
```

---

## Application Tabs

| Tab | Description |
|-----|-------------|
| **Games** | Browse games by date range, view predicted winner and win probability |
| **Game Detail** | Four Factors predicted vs actual side-by-side; manage player availability and expected minutes |
| **Assessment** | Model accuracy metrics (Brier score, log-loss, calibration curve); tune factor weights |
| **AI Chat** | Ask questions about predictions; optionally attach a specific game as context |

---

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/games` | List games with optional `date_from`, `date_to`, `status` filters |
| POST | `/api/games/refresh` | Fetch games from NBA API for a date range |
| GET | `/api/predictions/{game_id}` | Get Four Factors prediction for a game |
| POST | `/api/predictions/{game_id}/recalculate` | Force recalculation |
| GET | `/api/predictions/{game_id}/actuals` | Get actual Four Factors (completed games) |
| GET | `/api/games/{game_id}/roster` | Get roster with availability + expected minutes |
| PUT | `/api/games/{game_id}/players/{pid}/availability` | Update player availability or override minutes |
| GET | `/api/assessment/metrics` | Aggregate model accuracy metrics |
| GET | `/api/assessment/residuals` | Per-game prediction scatter data |
| PUT | `/api/assessment/weights` | Save new factor weights |
| POST | `/api/assessment/optimize` | Grid-search optimal weights (minimizes Brier score) |
| POST | `/api/chat/message` | Non-streaming chat |
| GET | `/api/chat/stream` | SSE streaming chat (`?message=...&game_id=...`) |
| GET/PUT | `/api/config` | Get or update app configuration |

---

## Architecture Notes

- All config is in `.env` — nothing hardcoded in source code.
- SQLite runs in WAL mode to allow concurrent reads during APScheduler writes.
- Predictions are cached in `game_predictions` table. A staleness warning appears if prediction is >4h old and game hasn't started.
- Defensive adjustment blends raw player projection (50%) with opponent-specific defensive tendency (50%), configurable via `def_blend_ratio`.
- Frontend is built to `frontend/dist/` and served as static files by FastAPI. All `/api/*` routes are registered before the catch-all static mount.
