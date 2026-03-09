# PLANNING.md — NBA Four Factors

## Architecture Overview

### Backend (FastAPI + SQLAlchemy + SQLite)
- Entry point: `backend/server.py`
- Config: `backend/config.py` (pydantic-settings, reads .env)
- All API routes prefixed `/api/`
- Static files (React build) mounted AFTER all API routes

### Frontend (React + Vite + TypeScript)
- Dev: Vite dev server proxies `/api/*` to `localhost:8986`
- Prod: Built to `frontend/dist/`, served by FastAPI `StaticFiles`

### Data Pipeline
- `nba_api` → SQLite → Prediction Engine → API → Frontend
- APScheduler runs refresh jobs every 4–6 hours

## Naming Conventions

### Python
- Modules: `snake_case.py`
- Classes: `PascalCase`
- Functions/variables: `snake_case`
- Constants: `UPPER_SNAKE_CASE`
- Type hints: always present
- Docstrings: Google style

### TypeScript/React
- Components: `PascalCase.tsx`
- Hooks: `useCamelCase.ts`
- Utility files: `camelCase.ts`
- Types/interfaces: `PascalCase`

## File Organization Rules
- Max 500 lines per file (refactor if approaching)
- Tests mirror `backend/` structure under `tests/`
- Each directory has `__init__.py` (Python) or `index.ts` (TS) if exporting

## Key Constants (from .env, never hardcoded)
- Port: 8986
- DB: `data/nba_four_factors.db`
- Season: `2025-26`
- Default weights: eFG%=40%, TOV%=25%, ORB%=20%, FTR=15%

## Module Responsibilities

| Module | Responsibility |
|--------|---------------|
| `backend/db/models.py` | ORM models only — no business logic |
| `backend/factors/formulas.py` | Pure math functions — no DB, no IO |
| `backend/factors/player_factors.py` | DB-backed rolling factor calculation |
| `backend/factors/team_prediction.py` | Compose player factors into team prediction |
| `backend/ingestion/nba_client.py` | All nba_api calls — rate limiting, retry, caching |
| `backend/api/schemas.py` | Pydantic request/response contracts only |
| `backend/chat/context_builder.py` | Build RAG context strings from DB for chat |

## Testing Strategy
- Unit tests: pure functions (formulas, metrics) with no DB/network
- Integration tests: use in-memory SQLite (conftest.py fixtures)
- API tests: use FastAPI TestClient
- Mock nba_api calls in ingestion tests
