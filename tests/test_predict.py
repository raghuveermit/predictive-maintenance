"""Tests for prediction task logic."""

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import (
    GradientBoostingClassifier,
    GradientBoostingRegressor,
)
from sklearn.preprocessing import StandardScaler

FEAT_COLS = (
    [f"{s}_rolling_mean_5" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_rolling_std_10" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_rolling_min_15" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_rolling_max_15" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_roc" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_cumsum_norm" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
    + [f"{s}_ewm" for s in ["T24", "T30", "T50", "Nf", "Nc", "Ps30"]]
)


@pytest.fixture(scope="session")
def stub_models() -> dict:
    """Minimal pkl bundles — CI safe, no real train.py required.

    Returns:
        Dict with 'rul' and 'failure' model bundles.
    """
    X_dummy = np.random.rand(50, len(FEAT_COLS))
    y_rul = np.random.uniform(0, 125, 50)
    y_fail = (y_rul < 30).astype(int)

    reg = GradientBoostingRegressor(n_estimators=5, random_state=42)
    clf = GradientBoostingClassifier(n_estimators=5, random_state=42)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X_dummy)
    reg.fit(X_scaled, y_rul)
    clf.fit(X_scaled, y_fail)

    return {
        "rul": {"model": reg, "scaler": scaler, "features": FEAT_COLS},
        "failure": {"model": clf, "scaler": scaler, "features": FEAT_COLS},
    }


def predict_batch(stub_models: dict, df: pd.DataFrame) -> tuple:
    """Replicate predict task logic.

    Args:
        stub_models: Fixture with rul and failure bundles.
        df: DataFrame with feature columns.

    Returns:
        Tuple of (rul_preds, fail_probs).
    """
    rul_bundle = stub_models["rul"]
    fail_bundle = stub_models["failure"]
    X = df.reindex(columns=rul_bundle["features"], fill_value=0)
    X_scaled = rul_bundle["scaler"].transform(X)
    rul_preds = np.clip(rul_bundle["model"].predict(X_scaled), 0, 125)
    fail_probs = fail_bundle["model"].predict_proba(X_scaled)[:, 1]
    return rul_preds, fail_probs


def risk_level(rul: float, prob: float) -> str:
    """Classify risk level.

    Args:
        rul: Remaining useful life.
        prob: Failure probability.

    Returns:
        Risk level string.
    """
    if rul < 15 or prob > 0.85:
        return "CRITICAL"
    if rul < 30 or prob > 0.70:
        return "HIGH"
    if rul < 60 or prob > 0.40:
        return "MEDIUM"
    return "LOW"


class TestPredictions:
    """Tests for prediction logic."""

    def test_rul_clipped(self, stub_models: dict) -> None:
        """RUL predictions must be in [0, 125]."""
        df = pd.DataFrame({c: np.random.rand(20) for c in FEAT_COLS})
        rul_preds, _ = predict_batch(stub_models, df)
        assert (rul_preds >= 0).all() and (rul_preds <= 125).all()

    def test_failure_prob_in_range(self, stub_models: dict) -> None:
        """Failure probabilities must be in [0, 1]."""
        df = pd.DataFrame({c: np.random.rand(20) for c in FEAT_COLS})
        _, fail_probs = predict_batch(stub_models, df)
        assert (fail_probs >= 0).all() and (fail_probs <= 1).all()

    @pytest.mark.parametrize(
        "rul,prob,expected",
        [
            (10, 0.50, "CRITICAL"),
            (20, 0.90, "CRITICAL"),
            (25, 0.72, "HIGH"),
            (50, 0.45, "MEDIUM"),
            (80, 0.20, "LOW"),
            (0, 1.0, "CRITICAL"),
        ],
    )
    def test_risk_level_branches(self, rul: float, prob: float, expected: str) -> None:
        """Risk level classification must be correct."""
        assert risk_level(rul, prob) == expected

    def test_missing_columns_handled(self, stub_models: dict) -> None:
        """Reindex with fill_value=0 must handle missing columns."""
        df = pd.DataFrame({"cycle_norm": [0.5, 0.6]})
        rul_preds, _ = predict_batch(stub_models, df)
        assert len(rul_preds) == 2

    def test_deterministic_with_seed(self, stub_models: dict) -> None:
        """Same input must produce same predictions."""
        df = pd.DataFrame({c: [0.5] * 10 for c in FEAT_COLS})
        rul1, prob1 = predict_batch(stub_models, df)
        rul2, prob2 = predict_batch(stub_models, df)
        np.testing.assert_array_almost_equal(rul1, rul2)
        np.testing.assert_array_almost_equal(prob1, prob2)
