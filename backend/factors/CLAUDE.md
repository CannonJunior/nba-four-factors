# Factors CLAUDE.md

## Port: 8986

## Rules
- `formulas.py` contains ONLY pure functions (no DB, no IO) — fully testable
- ORB% requires opponent DRB from the same game; fall back to team season avg if missing
- Players with < 3 games of history return None factors and are excluded from weighted avg
- Cache computed player factors in `player_factor_cache` table
