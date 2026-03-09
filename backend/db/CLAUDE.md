# DB CLAUDE.md

## Port: 8986

## Rules
- ORM models only in `models.py` — no business logic
- WAL mode enabled in `base.py`
- `migrations.py` runs `create_all()` on startup
- Always use `SessionLocal` context manager for DB sessions
