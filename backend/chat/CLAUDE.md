# Chat CLAUDE.md

## Port: 8986

## Rules
- Ollama model configured via OLLAMA_MODEL env var (never hardcoded)
- Check model availability via GET /api/tags at startup; log warning if absent
- Handle Ollama connection failures gracefully (return 503 with clear message, not 500)
- SSE streaming: use `text/event-stream` content type
