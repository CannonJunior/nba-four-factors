# Assessment CLAUDE.md

## Port: 8986

## Rules
- Weights must sum to 1.0 (validate: abs(sum - 1.0) < 0.001)
- Grid search weight increments: 0.05 steps
- Calibration: 10 probability bins from 0% to 100%
- Lower Brier score = better model
