"""Model training and saving module."""

import pickle
from pathlib import Path

import numpy as np
from sklearn.ensemble import (
    RandomForestClassifier,
    RandomForestRegressor,
    VotingClassifier,
    VotingRegressor,
)
from sklearn.linear_model import Ridge
from sklearn.metrics import (
    f1_score,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

import mlflow
from airflow.dags.utils.config import load_config
from airflow.dags.utils.db import DatabaseConnection
from airflow.dags.utils.logger import (
    get_logger,
    log_model_training_end,
    log_model_training_start,
)
from airflow.dags.utils.types import (
    FEATURE_SENSOR_IDS,
    RUL_ALERT_THRESHOLD,
    RUL_MAX,
    SENSOR_INDEX_TO_NAME,
)
from ml.data import load_training_data, validate_and_extract_data

logger = get_logger(__name__)


def train_and_save_models(
    X_train: np.ndarray,
    y_rul_train: np.ndarray,
    y_failure_train: np.ndarray,
    X_test: np.ndarray,
    y_rul_test: np.ndarray,
    y_failure_test: np.ndarray,
    scaler: StandardScaler,
    feature_cols: list[str],
    optuna_n_trials: int,
    mlflow_tracking_uri: str,
    mlflow_experiment_name: str,
) -> dict:
    """Train RUL regressor and failure classifier, save models.

    Args:
        X_train: Training features (scaled).
        y_rul_train: Training RUL targets.
        y_failure_train: Training failure indicators.
        X_test: Test features (scaled).
        y_rul_test: Test RUL targets.
        y_failure_test: Test failure indicators.
        scaler: StandardScaler fitted on training data.
        feature_cols: List of feature column names.
        optuna_n_trials: Number of Optuna trials.
        mlflow_tracking_uri: MLflow tracking server URI.
        mlflow_experiment_name: MLflow experiment name.

    Returns:
        Dictionary with keys:
        - rul_model: Trained ensemble regressor
        - failure_model: Trained ensemble classifier
        - scaler: Fitted StandardScaler
        - metrics: Dict of test metrics (mae, rmse, r2)
        - rul_pkl_path: Path to saved RUL model
        - failure_pkl_path: Path to saved failure model
    """
    logger.info("Training RUL ensemble (RandomForest + Ridge)...")
    rul_model = VotingRegressor(
        [
            ("rf", RandomForestRegressor(n_estimators=100, random_state=42)),
            ("ridge", Ridge(alpha=1.0)),
        ],
        weights=[0.7, 0.3],
    )
    rul_model.fit(X_train, y_rul_train)
    logger.info("RUL ensemble training complete")

    # Train failure classifier ensemble
    logger.info("Training failure ensemble (RandomForest)...")
    failure_model = VotingClassifier(
        [
            ("rf", RandomForestClassifier(n_estimators=100, random_state=42)),
        ]
    )
    failure_model.fit(X_train, y_failure_train)
    logger.info("Failure ensemble training complete")

    # Evaluation on test set
    logger.info("Evaluating on test set...")
    rul_pred = rul_model.predict(X_test)
    failure_pred_proba = failure_model.predict_proba(X_test)[:, 1]

    mae = mean_absolute_error(y_rul_test, rul_pred)
    rmse = float(np.sqrt(mean_squared_error(y_rul_test, rul_pred)))
    r2 = r2_score(y_rul_test, rul_pred)

    failure_auc = roc_auc_score(y_failure_test, failure_pred_proba)
    failure_f1 = f1_score(y_failure_test, (failure_pred_proba >= 0.5).astype(int))

    logger.info(
        f"Test metrics (RUL): MAE={mae:.4f}, RMSE={rmse:.4f}, R²={r2:.4f} | "
        f"(Failure): AUC={failure_auc:.4f}, F1={failure_f1:.4f}"
    )

    # Log metrics and parameters
    mlflow.log_metrics(
        {
            "mae": float(mae),
            "rmse": float(rmse),
            "r2": float(r2),
            "failure_auc": float(failure_auc),
            "failure_f1": float(failure_f1),
            "n_test_samples": int(X_test.shape[0]),
        }
    )
    mlflow.log_params({"model_type": "ensemble_rf_gb_ridge"})

    # Serialize and save models
    logger.info("Saving ensemble models to pickle...")
    output_dir = Path("ml")
    output_dir.mkdir(exist_ok=True)

    rul_pkl_path = output_dir / "rul_model_ensemble-v1.pkl"
    failure_pkl_path = output_dir / "failure_model_ensemble-v1.pkl"

    # Bundle: model + scaler + feature names (for consistent prediction)
    with open(rul_pkl_path, "wb") as f:
        pickle.dump(
            {"model": rul_model, "scaler": scaler, "features": feature_cols},
            f,
        )

    with open(failure_pkl_path, "wb") as f:
        pickle.dump(
            {"model": failure_model, "scaler": scaler, "features": feature_cols},
            f,
        )

    logger.info(f"Models saved to {output_dir}")

    # Log artifacts to MLflow
    try:
        mlflow.log_artifact(str(rul_pkl_path))
        mlflow.log_artifact(str(failure_pkl_path))
    except Exception as e:
        logger.warning(f"Could not log model artifacts to MLflow: {e}")

    return {
        "rul_model": rul_model,
        "failure_model": failure_model,
        "scaler": scaler,
        "metrics": {"mae": mae, "rmse": rmse, "r2": r2},
        "rul_pkl_path": str(rul_pkl_path),
        "failure_pkl_path": str(failure_pkl_path),
    }


def train_initial_model() -> None:
    """Train initial RUL and failure models with Optuna optimization.

    Loads data (from DB or CSV), performs engine-based train/test split,
    trains regressor and classifier with Optuna hyperparameter tuning,
    evaluates on test set, and saves models to pickle files with artifacts
    logged to MLflow.

    EDA Insights:
    - Train/test split: Engine-based (80/20), not random row-based
      * Prevents data leakage (same engine in train & test)
      * Ensures true generalization to unseen engines
    - Features: 15 sensors × 7 transformations = 105 engineered features
      * Drops low-variance sensors (1, 5, 18, 19, 20, 21)
      * Each transformation captures different temporal patterns
    - Targets:
      * RUL (regression): Continuous, capped at RUL_MAX (125)
      * Failure (classification): Binary (0/1 based on RUL_ALERT_THRESHOLD=30)
    """
    logger.info("=" * 80)
    logger.info("TRAINING INITIAL MODEL (xgb-v1-baseline)")
    logger.info("=" * 80)

    # Step 1: Load training data
    logger.info("\n[Step 1] Loading training data...")
    results, feature_cols = load_training_data()

    # Step 2: Extract and validate data
    logger.info("\n[Step 2] Extracting and validating data...")
    engines, X_full, y_rul, y_failure = validate_and_extract_data(results, feature_cols)

    # Step 3: Engine-based train/test split
    logger.info("\n[Step 3] Splitting data by engine (80/20)...")
    unique_engines = np.unique(engines)
    n_train_engines = int(len(unique_engines) * 0.8)
    train_engines = unique_engines[:n_train_engines]
    train_mask = np.isin(engines, train_engines)

    X_train = X_full[train_mask]
    y_rul_train = y_rul[train_mask]
    y_failure_train = y_failure[train_mask]

    X_test = X_full[~train_mask]
    y_rul_test = y_rul[~train_mask]
    y_failure_test = y_failure[~train_mask]

    logger.info(
        f"Train set: {len(train_engines)} engines, "
        f"{X_train.shape[0]} samples, {y_failure_train.mean():.2%} critical"
    )
    logger.info(
        f"Test set: {len(unique_engines) - n_train_engines} engines, "
        f"{X_test.shape[0]} samples, {y_failure_test.mean():.2%} critical"
    )

    # Step 4: Feature normalization
    logger.info("\n[Step 4] Normalizing features...")
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    logger.info(
        f"Scaler fitted on {X_train_scaled.shape[0]} samples "
        f"({X_train_scaled.shape[1]} features)"
    )

    # Step 5: Model training with MLflow tracking
    logger.info("\n[Step 5] Initializing MLflow and training models...")
    db_config, mlflow_config, pipeline_config = load_config()

    # Use MLflow tracking URI from config (set in .env)
    tracking_uri = mlflow_config.tracking_uri

    mlflow.set_tracking_uri(tracking_uri)
    logger.info(f"MLflow tracking URI: {tracking_uri}")

    mlflow.set_experiment("predictive-maintenance")

    with mlflow.start_run(run_name="xgb-v1-baseline"):
        log_model_training_start(logger, "xgb-v1", pipeline_config.optuna_n_trials)

        # Log EDA findings and feature engineering metadata
        # (Skip if artifact store unavailable - not critical for training)
        try:
            mlflow.log_dict(
                {
                    "eda_findings": {
                        "n_samples": len(results),
                        "n_features": len(feature_cols),
                        "n_engines": len(unique_engines),
                        "selected_sensors": len(FEATURE_SENSOR_IDS),
                        "low_variance_sensors_dropped": len(
                            [s for s in range(1, 22) if s not in SENSOR_INDEX_TO_NAME]
                        ),
                        "timestamp_target": "RUL (cycles until failure)",
                        "rul_range": [float(y_rul.min()), float(y_rul.max())],
                        "rul_max_cap": RUL_MAX,
                        "failure_threshold": RUL_ALERT_THRESHOLD,
                        "train_test_split": "engine-based (80/20)",
                        "feature_engineering": "7 transformations per sensor",
                    }
                },
                artifact_file="eda_findings.json",
            )
        except Exception as e:
            logger.warning(f"Could not log EDA findings artifact: {e}")

        # Train and save models
        result = train_and_save_models(
            X_train_scaled,
            y_rul_train,
            y_failure_train,
            X_test_scaled,
            y_rul_test,
            y_failure_test,
            scaler,
            feature_cols,
            pipeline_config.optuna_n_trials,
            tracking_uri,
            mlflow_config.experiment_name,
        )

        # Step 6: Database bookkeeping
        logger.info("\n[Step 6] Recording model version in database...")
        db = DatabaseConnection(db_config.db_url)
        db.insert_model_version(
            version_tag="ensemble-v1",
            rul_pkl_path=result["rul_pkl_path"],
            failure_pkl_path=result["failure_pkl_path"],
            mae=result["metrics"]["mae"],
            rmse=result["metrics"]["rmse"],
            r2=result["metrics"]["r2"],
            trigger_reason="INITIAL",
        )

        log_model_training_end(
            logger,
            "ensemble-v1",
            result["metrics"]["mae"],
            result["metrics"]["rmse"],
            result["metrics"]["r2"],
        )

        logger.info("=" * 80)
        logger.info("MODEL TRAINING COMPLETE")
        logger.info("=" * 80)
