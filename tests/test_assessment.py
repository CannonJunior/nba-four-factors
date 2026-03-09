"""
Unit tests for backend/assessment/metrics.py and tuning.py.
"""

import math

import pytest

from backend.assessment.metrics import (
    _mae,
    _rmse,
    _bias,
    _pearson_r,
    MIN_GAMES_FOR_METRICS,
)
from backend.assessment.tuning import _generate_valid_weights


class TestMae:
    def test_expected_use(self):
        preds = [0.50, 0.55, 0.45]
        actuals = [0.48, 0.52, 0.47]
        result = _mae(preds, actuals)
        expected = (0.02 + 0.03 + 0.02) / 3
        assert result == pytest.approx(expected)

    def test_perfect_predictions(self):
        preds = [0.50, 0.55, 0.45]
        assert _mae(preds, preds) == pytest.approx(0.0)

    def test_empty_returns_zero(self):
        assert _mae([], []) == pytest.approx(0.0)


class TestRmse:
    def test_expected_use(self):
        preds = [0.50, 0.60]
        actuals = [0.45, 0.55]
        result = _rmse(preds, actuals)
        expected = math.sqrt(((0.05) ** 2 + (0.05) ** 2) / 2)
        assert result == pytest.approx(expected)

    def test_perfect_predictions(self):
        preds = [0.50, 0.55]
        assert _rmse(preds, preds) == pytest.approx(0.0)

    def test_rmse_penalizes_large_errors_more_than_mae(self):
        """RMSE should be >= MAE for any error distribution."""
        preds = [0.50, 0.60, 0.30]
        actuals = [0.40, 0.50, 0.50]
        assert _rmse(preds, actuals) >= _mae(preds, actuals)


class TestBias:
    def test_over_prediction(self):
        """Positive bias means predictions are too high."""
        preds = [0.55, 0.60]
        actuals = [0.50, 0.55]
        assert _bias(preds, actuals) == pytest.approx(0.05)

    def test_under_prediction(self):
        """Negative bias means predictions are too low."""
        preds = [0.45, 0.50]
        actuals = [0.50, 0.55]
        assert _bias(preds, actuals) == pytest.approx(-0.05)

    def test_unbiased(self):
        """Zero bias for symmetric errors."""
        preds = [0.60, 0.40]
        actuals = [0.50, 0.50]
        assert _bias(preds, actuals) == pytest.approx(0.0)


class TestPearsonR:
    def test_perfect_positive_correlation(self):
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [2.0, 4.0, 6.0, 8.0, 10.0]
        assert _pearson_r(x, y) == pytest.approx(1.0)

    def test_perfect_negative_correlation(self):
        x = [1.0, 2.0, 3.0, 4.0, 5.0]
        y = [10.0, 8.0, 6.0, 4.0, 2.0]
        assert _pearson_r(x, y) == pytest.approx(-1.0)

    def test_insufficient_data_returns_zero(self):
        assert _pearson_r([1.0, 2.0], [1.0, 2.0]) == 0.0

    def test_no_variance_returns_zero(self):
        """Constant series has zero standard deviation → return 0."""
        x = [1.0, 1.0, 1.0, 1.0]
        y = [1.0, 2.0, 3.0, 4.0]
        assert _pearson_r(x, y) == pytest.approx(0.0)


class TestGenerateValidWeights:
    def test_all_weights_sum_to_one(self):
        """Every generated weight combination must sum to 1.0."""
        weights = _generate_valid_weights(step=0.10)  # Coarser grid for speed
        for w in weights:
            total = w.efg + w.tov + w.orb + w.ftr
            assert abs(total - 1.0) < 0.001, f"Weights {w} sum to {total}"

    def test_all_weights_non_negative(self):
        """All individual weights must be >= 0."""
        weights = _generate_valid_weights(step=0.10)
        for w in weights:
            assert w.efg >= 0
            assert w.tov >= 0
            assert w.orb >= 0
            assert w.ftr >= 0

    def test_default_weights_included(self):
        """The standard 40/25/20/15 weights must be in the generated set."""
        weights = _generate_valid_weights(step=0.05)
        standard = (0.40, 0.25, 0.20, 0.15)
        found = any(
            abs(w.efg - standard[0]) < 0.001
            and abs(w.tov - standard[1]) < 0.001
            and abs(w.orb - standard[2]) < 0.001
            and abs(w.ftr - standard[3]) < 0.001
            for w in weights
        )
        assert found, "Standard 40/25/20/15 weights not in grid search space"
