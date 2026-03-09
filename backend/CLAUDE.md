# Backend CLAUDE.md

## CRITICAL: Port
- This application runs on **port 8986 ONLY**
- Entry point: `server.py` → `uvicorn.run(app, host=HOST, port=8986)`

## Rules
- All config via pydantic-settings (`config.py`) reading `.env` — never hardcode values
- Max 500 lines per file
- Use `uv` for all package management
- Run with: `uv run backend/server.py` from project root
