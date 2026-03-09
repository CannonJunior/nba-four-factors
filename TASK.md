# TASK.md — NBA Four Factors Project

## Active Tasks

### Phase 8: Integration & Data Seeding
- [ ] Pull llama3.2:3b via `ollama pull llama3.2:3b` (qwen2.5:3b is available as fallback)
- [ ] Seed March 2026 data: bootstrap teams, games, player logs, box scores
  - `uv run backend/server.py` then call `POST /api/games/refresh`
- [ ] Run end-to-end smoke test against live backend

## Completed

### Phase 1: Foundation — 2026-03-08
- [x] Create project structure, pyproject.toml, .env
- [x] Create CLAUDE.md files in each directory
- [x] Create documentation files (PLANNING.md, TASK.md, MEMOIZE.md)
- [x] Install uv dependencies
- [x] Create backend/config.py (pydantic-settings)
- [x] Create backend/db/base.py, models.py, migrations.py
- [x] Create backend/factors/formulas.py (pure functions)
- [x] Create tests/conftest.py + tests/test_formulas.py

### Phase 2: Data Ingestion — 2026-03-08
- [x] Create backend/ingestion/nba_client.py (rate-limited wrapper)
- [x] Create backend/ingestion/team_ingestion.py
- [x] Create backend/ingestion/game_ingestion.py
- [x] Create backend/ingestion/player_ingestion.py
- [x] Create backend/ingestion/scheduler.py (APScheduler)

### Phase 3: Prediction Engine — 2026-03-08
- [x] Create backend/factors/player_factors.py
- [x] Create backend/factors/team_prediction.py
- [x] Create backend/factors/actuals.py
- [x] Create tests for prediction engine (59 tests passing)

### Phase 4: API Layer — 2026-03-08
- [x] Create backend/api/schemas.py
- [x] Create backend/server.py
- [x] Create routes_games.py, routes_players.py, routes_predictions.py
- [x] Create routes_config.py

### Phase 5: Assessment — 2026-03-08
- [x] Create backend/assessment/metrics.py
- [x] Create backend/assessment/tuning.py
- [x] Create backend/api/routes_assessment.py
- [x] Create tests/test_assessment.py

### Phase 6: Chat — 2026-03-08
- [x] Create backend/chat/ollama_client.py
- [x] Create backend/chat/context_builder.py
- [x] Create backend/chat/prompts.py
- [x] Create backend/api/routes_chat.py

### Phase 7: Frontend — 2026-03-08
- [x] Scaffold React + Vite (TypeScript) frontend with Tailwind CSS, Recharts, Zustand
- [x] Create types/index.ts, api/client.ts, api/games.ts, api/predictions.ts, api/assessment.ts, api/chat.ts
- [x] Create store/appStore.ts (Zustand)
- [x] Implement App.tsx (tab router)
- [x] Implement GamesTab.tsx
- [x] Implement GameDetailTab.tsx
- [x] Implement AssessmentTab.tsx
- [x] Implement ChatTab.tsx
- [x] Build frontend (`npm run build` — success, 59 tests passing)

### Phase 8: Integration (partial) — 2026-03-08
- [x] Wire Vite dist to FastAPI StaticFiles (server.py serves frontend/dist)
- [x] Write README.md with setup/run instructions

## Discovered During Work
- SQLAlchemy couldn't auto-detect Game↔PlayerAvailability join via string key — resolved by removing the ORM relationship and using explicit queries
- `npm create vite@latest` requires interactive TTY — worked around with manual npm init + npm install
- Recharts `Scatter.fill` only accepts string, not function — resolved by splitting into two Scatter series
