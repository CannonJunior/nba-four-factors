# NBA Four Factors — Context Engineering Prompt

## Project Purpose
Predict NBA game outcomes using Dean Oliver's Four Factors model. For each game, predict what Four Factors statistics each team will produce based on their expected lineup and playing time, then use those predicted factors to determine a win probability.

## Core Model
The Four Factors explain ~96% of the variance in team wins:

| Factor | Formula | Weight | Direction |
|--------|---------|--------|-----------|
| eFG%   | (FGM + 0.5×FG3M) / FGA | 40% | Higher = better |
| TOV%   | TOV / (FGA + 0.44×FTA + TOV) | 25% | Lower = better |
| ORB%   | ORB / (ORB + OppDRB) | 20% | Higher = better |
| FTR    | FTA / FGA | 15% | Higher = better |

Composite Score = 0.40×eFG% − 0.25×TOV% + 0.20×ORB% + 0.15×FTR

Win Probability = sigmoid(k × (home_composite − away_composite + home_adv))
where k and home_adv are tunable parameters stored in the database config table.

## Prediction Method
1. For each team, get expected lineup and expected minutes per player
2. Compute each player's rolling N-game average Four Factors (using stats from games before the prediction date)
3. Weight each player's factors by their expected share of team minutes
4. Apply defensive adjustment: blend raw offensive projection with opponent's defensive tendencies
5. Compute composite score for each team → win probability via logistic function

## Scope
- Season: 2025-26 (season_id = "22025")
- Initial focus: March 2026 games
- Completed games: show both predicted factors AND actual factors from box scores
- Upcoming games: show predictions only
- Architecture designed to scale to full 2025-26 season

## Goals & Constraints
- Never hardcode values that can go in config/DB
- Player availability changes MUST propagate to game predictions immediately
- All config (weights, logistic k, rolling_n, ollama_model) stored in DB `config` table
- Assessment tab: support real-time tuning of weights and logistic parameters
- AI chat: RAG pattern — pull relevant DB context for each question

## File Structure
See PLANNING.md for full module layout and naming conventions.

## Running the App
```bash
# Backend
uv run backend/server.py          # runs on port 8986

# Frontend dev
cd frontend && npm run dev         # Vite dev server, proxies /api to 8986

# Tests
uv run pytest tests/ -v

# Data ingestion (manual trigger)
uv run backend/ingestion/game_ingestion.py
```
