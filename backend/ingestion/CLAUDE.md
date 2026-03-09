# Ingestion CLAUDE.md

## Port: 8986

## Rules
- ALL nba_api calls go through `nba_client.py` (rate limiting + retry)
- 600ms minimum sleep between nba_api calls (stats.nba.com throttles)
- Manual override (source="manual") in player_availability is NEVER overwritten by auto-ingestion
- Cache check: skip fetching if record is < 4 hours old and game is completed
