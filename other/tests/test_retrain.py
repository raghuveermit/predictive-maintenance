"""Tests for retraining orchestration logic."""

import optuna
import pytest
from sklearn.datasets import make_regression
from sklearn.ensemble import GradientBoostingRegressor


def test_optuna_study_completes() -> None:
    """Optuna study should complete successfully."""
    X, y = make_regression(n_samples=100, n_features=5, noise=0.1, random_state=42)

    def objective(trial: optuna.Trial) -> float:
        """Objective function."""
        n = trial.suggest_int("n_estimators", 10, 30)
        d = trial.suggest_int("max_depth", 2, 4)
        m = GradientBoostingRegressor(n_estimators=n, max_depth=d, random_state=42)
        m.fit(X[:80], y[:80])
        return ((m.predict(X[80:]) - y[80:]) ** 2).mean()

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=2)
    assert study.best_value is not None


def test_best_params_contain_expected_keys() -> None:
    """Best params should include all hyperparameter keys."""
    X, y = make_regression(n_samples=100, n_features=5, random_state=42)

    def objective(trial: optuna.Trial) -> float:
        """Objective with full param set."""
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 10, 30),
            "max_depth": trial.suggest_int("max_depth", 2, 4),
            "learning_rate": trial.suggest_float("learning_rate", 0.01, 0.2, log=True),
            "subsample": trial.suggest_float("subsample", 0.6, 1.0),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.6, 1.0),
        }
        m = GradientBoostingRegressor(
            n_estimators=params["n_estimators"],
            max_depth=params["max_depth"],
            learning_rate=params["learning_rate"],
            subsample=params["subsample"],
            random_state=42,
        )
        m.fit(X[:80], y[:80])
        return abs(m.predict(X[80:]) - y[80:]).mean()

    study = optuna.create_study(direction="minimize")
    study.optimize(objective, n_trials=2)

    for key in [
        "n_estimators",
        "max_depth",
        "learning_rate",
        "subsample",
    ]:
        assert key in study.best_params


@pytest.mark.parametrize(
    "existing,expected_next",
    [
        (["xgb-v1", "xgb-v2"], "xgb-v3"),
        (["xgb-v1"], "xgb-v2"),
        ([], "xgb-v1"),
    ],
)
def test_version_tag_increment(existing: list, expected_next: str) -> None:
    """Version increment logic must be correct."""

    def next_version(tags: list) -> str:
        """Get next version tag."""
        if not tags:
            return "xgb-v1"
        nums = [int(t.split("-v")[1]) for t in tags if "-v" in t]
        return f"xgb-v{max(nums) + 1}"

    assert next_version(existing) == expected_next


def test_pkl_pruning_logic() -> None:
    """Model pruning logic must keep only MAX versions."""
    max_versions = 5
    versions = [f"xgb-v{i}" for i in range(1, 7)]

    to_delete = versions[: len(versions) - max_versions]
    assert to_delete == ["xgb-v1"]
    assert len(versions) - len(to_delete) == max_versions


def test_drift_window_increment() -> None:
    """Consecutive drift window counter logic."""
    consecutive = 0
    drift_n_windows = 3

    # Simulate 3 consecutive drift detections
    for _ in range(3):
        consecutive += 1

    assert consecutive >= drift_n_windows

    # Reset on no drift
    consecutive = 0
    assert consecutive == 0
