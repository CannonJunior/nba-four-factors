# Tests CLAUDE.md

## Port: 8986

## Rules
- conftest.py provides in-memory SQLite fixtures (never use the real DB)
- Mock all nba_api calls — tests must run offline
- Each test module: 1 expected use test, 1 edge case, 1 failure case minimum
- Run: `uv run pytest tests/ -v` from project root
