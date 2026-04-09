from typing import Any

import numpy as np
from sklearn.ensemble import (
    RandomForestClassifier,
    RandomForestRegressor,
    VotingClassifier,
    VotingRegressor,
)
from sklearn.linear_model import Ridge

try:
    from utils.types import OPTUNA_N_TRIALS
except ModuleNotFoundError:
    from airflow.dags.utils.types import OPTUNA_N_TRIALS  # noqa: F401


class EnsembleModelOptimizer:
    """Ensemble learning with RandomForest, GradientBoosting, and Ridge stacking."""

    def __init__(
        self,
        tracking_uri: str,
        experiment_name: str,
        n_trials: int = OPTUNA_N_TRIALS,
    ) -> None:
        """
        Args:
            tracking_uri: MLflow tracking URI (unused, kept for API compatibility).
            experiment_name: MLflow experiment name (unused, kept for API compatibility).
            n_trials: Unused, kept for API compatibility.
        """
        self.tracking_uri = tracking_uri
        self.experiment_name = experiment_name
        self.n_trials = n_trials
        self.ensemble_model: VotingRegressor | VotingClassifier | None = None
        self.meta_model: Ridge | None = None
        self.base_models: dict[str, Any] = {}

    def optimize_regressor(
        self, X_train: np.ndarray, y_train: np.ndarray
    ) -> dict[str, Any]:
        """Train ensemble of RF + Ridge regressors (fast alternative).

        Args:
            X_train: Training features (full data).
            y_train: Training RUL targets (full data).

        Returns:
            Empty dict (kept for API compatibility).
        """
        # Base model 1: RandomForest (fast, parallel-friendly)
        rf_model = RandomForestRegressor(
            n_estimators=100,
            max_depth=12,
            min_samples_split=10,
            min_samples_leaf=4,
            max_features="sqrt",
            random_state=42,
            n_jobs=-1,
        )
        rf_model.fit(X_train, y_train)

        # Base model 2: Ridge (fast, linear)
        ridge_model = Ridge(alpha=1.0)
        ridge_model.fit(X_train, y_train)

        self.base_models = {
            "rf": rf_model,
            "ridge": ridge_model,
        }

        # Create voting ensemble (using already-fitted estimators)
        # Voting ensemble requires fit() to be called even with pre-fitted estimators
        self.ensemble_model = VotingRegressor(
            estimators=[
                ("rf", rf_model),
                ("ridge", ridge_model),
            ],
            weights=[0.7, 0.3],  # RF: 70%, Ridge: 30%
        )
        # Note: fit() will be called by the user (ml.model.py) before predict()
        # We store the pre-fitted estimators for use by the ensemble

        return {}

    def optimize_classifier(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
    ) -> dict[str, Any]:
        """Train ensemble of RF classifiers (fast alternative).

        Args:
            X_train: Training features (full data).
            y_train: Binary failure labels (full data).

        Returns:
            Empty dict (kept for API compatibility).
        """
        # Base model 1: RandomForest classifier (fast, parallel-friendly)
        rf_clf = RandomForestClassifier(
            n_estimators=100,
            max_depth=12,
            min_samples_split=10,
            min_samples_leaf=4,
            max_features="sqrt",
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )
        rf_clf.fit(X_train, y_train)

        self.base_models = {
            "rf_clf": rf_clf,
        }

        # Create voting ensemble (using already-fitted estimators)
        self.ensemble_model = VotingClassifier(
            estimators=[
                ("rf", rf_clf),
            ],
            voting="soft",  # Use probability predictions
        )
        # Note: fit() will be called by the user (ml.model.py) before predict()

        return {}
