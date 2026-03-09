# MEMOIZE.md — Configuration & Key Facts

## Port
- **Always use port 8986** — never change without explicit user permission

## NBA Four Factors Formulas
- eFG% = (FGM + 0.5 × FG3M) / FGA  [weight: 40%]
- TOV% = TOV / (FGA + 0.44 × FTA + TOV)  [weight: 25%, lower=better]
- ORB% = player_oreb / (player_oreb + opp_dreb_same_game)  [weight: 20%]
- FTR  = FTA / FGA  [weight: 15%]
- Composite = 0.40×eFG% − 0.25×TOV% + 0.20×ORB% + 0.15×FTR

## Season
- Current season: **2025-26** (season_id = "22025")
- Target date range: **March 2026** (2026-03-01 to 2026-03-31)

## Data Source
- Primary: `nba_api` Python library (stats.nba.com)
- Rate limit: 600ms minimum between calls
- Max retries: 3 (exponential backoff: 1s, 2s, 4s)

## Ollama
- Default model: `llama3.2:3b` (may need `ollama pull llama3.2:3b`)
- Fallback available: `qwen2.5:3b` (already pulled on this machine)
- Base URL: `http://localhost:11434`

## Tech Decisions
- Package manager: **uv** (never pip)
- Virtual env: **venv_linux**
- DB: SQLite with WAL mode enabled
- ORM: SQLAlchemy 2.x (async not used — keep sync for simplicity)
- Frontend: React + Vite (TypeScript) + Tailwind CSS + Recharts + Zustand

## User Preferences
- Expected minutes: rolling recent average (configurable N, default 10) + manual override
- Player availability: both auto-fetch from NBA API + manual UI toggle
