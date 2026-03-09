# API CLAUDE.md

## Port: 8986

## Rules
- ALL /api/* routes must be registered BEFORE the StaticFiles catch-all mount
- schemas.py defines the request/response contract — keep business logic out of route handlers
- Use dependency injection for DB sessions (FastAPI Depends)
- Predictions older than 4 hours: include staleness_warning in response
