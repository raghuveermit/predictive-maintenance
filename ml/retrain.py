"""Layer 3 — Retraining orchestration triggered by drift detection."""

import pickle
from pathlib import Path
from typing import Any

import mlflow.xgboost
import numpy as np
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

import mlflow

try:
    from airflow.models import Variable  # type: ignore

    HAS_AIRFLOW = True
except ImportError:
    HAS_AIRFLOW = False

from airflow.dags.utils.config import load_config
from airflow.dags.utils.db import DatabaseConnection
from airflow.dags.utils.logger import (
    get_logger,
    log_model_training_end,
    log_model_training_start,
)
from airflow.dags.utils.types import (
    RUL_ALERT_THRESHOLD,
    RUL_MAX,
)
from ml.features import generate_feature_column_names

logger = get_logger(__name__)


class RetrainingOrchestrator:
    """Orchestrate model retraining after drift detection."""

    def __init__(
        self, db_config: Any, mlflow_config: Any, pipeline_config: Any
    ) -> None:
        """Initialize retraining orchestrator.

        Args:
            db_config: Database configuration.
            mlflow_config: MLflow configuration.
            pipeline_config: Pipeline configuration.
        """
        self.db = DatabaseConnection(db_config.db_url)
        self.mlflow_config = mlflow_config
        self.pipeline_config = pipeline_config

    def get_next_version_tag(self) -> str:
        """Get next model version tag by incrementing previous version.

        Returns:
            New version tag (e.g., 'xgb-v2').
        """
        # Query for max version number
        results = self.db.execute_query(
            "SELECT MAX(CAST(SUBSTRING(version_tag, 5) AS INTEGER)) FROM model_versions"
        )
        current_version = 1
        if results and results[0][0] is not None:
            current_version = results[0][0] + 1
        return f"xgb-v{current_version}"

    def load_training_data(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, list]:
        """Load all engineered features from database.

        Returns:
            Tuple of (X_train, y_rul, y_failure, feature_cols) arrays.
        """
        # Query all engineered features with RUL
        results = self.db.execute_query(
            "SELECT * FROM engineered_features ef "
            "JOIN rul ON ef.index = rul.index "
            "WHERE ef.index IS NOT NULL"
        )

        if not results:
            raise ValueError("No training data available in engineered_features")

        # Use shared feature column generation from ml/features.py
        feature_cols = generate_feature_column_names()

        # Extract feature columns from database results
        # Assumes results format matches the SELECT query output
        # WARNING: This assumes first N columns in query are engineered features
        # in the same order as feature_cols, matching the SELECT order
        num_features = len(feature_cols)
        X_train = np.array([row[:num_features] for row in results])
        y_rul = np.array([min(row[-1], RUL_MAX) for row in results])
        y_failure = (y_rul <= RUL_ALERT_THRESHOLD).astype(int)

        return X_train, y_rul, y_failure, feature_cols

    def execute_retrain(self) -> str:
        """Execute retraining pipeline.

        Returns:
            New model version tag.
        """
        logger.info("Starting retraining pipeline...")

        # Get next version
        new_version = self.get_next_version_tag()
        logger.info(f"Training new model version: {new_version}")

        # Load training data (retraining: DB only, no CSV fallback)
        X_train, y_rul, y_failure, feature_cols = self.load_training_data()

        # Normalize
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)

        # Initialize MLflow run
        mlflow.set_tracking_uri(self.mlflow_config.tracking_uri)
        with mlflow.start_run(run_name=f"{new_version}-retrain"):
            log_model_training_start(
                logger, new_version, self.pipeline_config.optuna_n_trials
            )

            # Train RUL regressor (XGBoost with default hyperparams)
            logger.info("Training RUL regressor...")
            rul_model = XGBRegressor(
                n_estimators=100,
                max_depth=5,
                learning_rate=0.1,
                tree_method="hist",
                eval_metric="mae",
                random_state=42,
            )
            rul_model.fit(X_train_scaled, y_rul)

            # Train failure classifier (XGBoost with default hyperparams)
            logger.info("Training failure classifier...")
            failure_model = XGBClassifier(
                n_estimators=100,
                max_depth=5,
                learning_rate=0.1,
                tree_method="hist",
                eval_metric="auc",
                random_state=42,
            )
            failure_model.fit(X_train_scaled, y_failure)

            # Calculate metrics on training set
            rul_pred = rul_model.predict(X_train_scaled)
            mae = mean_absolute_error(y_rul, rul_pred)
            rmse = float(np.sqrt(mean_squared_error(y_rul, rul_pred)))
            r2 = r2_score(y_rul, rul_pred)

            logger.info(
                f"Training metrics: MAE={mae:.4f}, RMSE={rmse:.4f}, R²={r2:.4f}"
            )

            # Log to MLflow
            mlflow.log_metrics({"mae": mae, "rmse": rmse, "r2": r2})
            mlflow.log_params(
                {
                    "model_type": "xgboost",
                    "rul_n_estimators": 100,
                    "rul_max_depth": 5,
                    "rul_learning_rate": 0.1,
                    "failure_n_estimators": 100,
                    "failure_max_depth": 5,
                    "failure_learning_rate": 0.1,
                }
            )

            # Save models as pickle bundles (feature_cols already from load_training_data)
            output_dir = Path("ml")
            output_dir.mkdir(exist_ok=True)

            # feature_cols already obtained from load_training_data() above
            rul_pkl_path = output_dir / f"rul_model_{new_version}.pkl"
            failure_pkl_path = output_dir / f"failure_model_{new_version}.pkl"

            with open(rul_pkl_path, "wb") as f:
                pickle.dump(
                    {
                        "model": rul_model,
                        "scaler": scaler,
                        "features": feature_cols,
                    },
                    f,
                )

            with open(failure_pkl_path, "wb") as f:
                pickle.dump(
                    {
                        "model": failure_model,
                        "scaler": scaler,
                        "features": feature_cols,
                    },
                    f,
                )

            # Log artifacts
            mlflow.log_artifact(str(rul_pkl_path))
            mlflow.log_artifact(str(failure_pkl_path))

            # Deactivate old models and insert new version
            self.db.deactivate_all_models()
            self.db.insert_model_version(
                version_tag=new_version,
                rul_pkl_path=str(rul_pkl_path),
                failure_pkl_path=str(failure_pkl_path),
                mae=mae,
                rmse=rmse,
                r2=r2,
                trigger_reason="RETRAIN",
            )

            # Log to database
            self.db.execute_insert_update(
                "INSERT INTO pipeline_logs "
                "(dag_id, task_id, run_id, level, message) "
                "VALUES ('main_pipeline', 'retrain_task', :run_id, "
                "'INFO', :message)",
                {
                    "run_id": "retrain",
                    "message": f"Retrained model {new_version} with MAE={mae:.4f}",
                },
            )

            log_model_training_end(logger, new_version, mae, rmse, r2)

            return new_version

    def cleanup_old_models(self) -> None:
        """Prune old model versions to stay under MAX_MODEL_VERSIONS."""
        logger.info("Checking model version cleanup...")

        # Get all models ordered by creation date
        results = self.db.execute_query(
            "SELECT id, rul_pkl_path, failure_pkl_path "
            "FROM model_versions ORDER BY trained_at ASC"
        )

        if len(results) > self.pipeline_config.max_model_versions:
            to_delete = results[
                : len(results) - self.pipeline_config.max_model_versions
            ]

            for row in to_delete:
                model_id = row[0]
                rul_path = row[1]
                failure_path = row[2]

                # Delete pkl files
                try:
                    Path(rul_path).unlink()
                    Path(failure_path).unlink()
                    logger.info(f"Deleted model files for version {model_id}")
                except Exception as e:
                    logger.warning(f"Failed to delete model file: {e}")

                # Delete from database
                self.db.execute_insert_update(
                    "DELETE FROM model_versions WHERE id = :id",
                    {"id": model_id},
                )
                logger.info(f"Purged model version {model_id} from database")


def execute_retrain() -> None:
    """Main entry point for retrain task."""
    logger.info("Loading configuration...")
    db_config, mlflow_config, pipeline_config = load_config()

    orchestrator = RetrainingOrchestrator(db_config, mlflow_config, pipeline_config)

    try:
        new_version = orchestrator.execute_retrain()
        logger.info(f"Retrain successful: {new_version}")

        # Try to set Airflow Variable if available
        if HAS_AIRFLOW:
            try:
                Variable.set("active_model_version", new_version)
                Variable.set("retrain_requested", "false")
                Variable.set("consecutive_drift_windows", "0")
                logger.info("Updated Airflow Variables")
            except Exception as e:
                logger.warning(f"Failed to update Airflow Variables: {e}")
        else:
            logger.warning("Airflow not available for variable updates")

        orchestrator.cleanup_old_models()

    except Exception as e:
        logger.error(f"Retrain failed: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    execute_retrain()
