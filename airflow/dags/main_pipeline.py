"""Main Airflow DAG for predictive maintenance pipeline.

Schedule: Every 30 minutes
Tasks: simulate_stream → quality_check → dbt_run → dbt_test → predict →
       monitor → check_retrain → [retrain | skip_retrain]
"""

import os
import sys
from datetime import datetime, timedelta

import pandas as pd

import mlflow
from airflow import DAG  # type: ignore
from airflow.models import Variable  # type: ignore
from airflow.providers.standard.operators.bash import BashOperator  # type: ignore
from airflow.providers.standard.operators.python import (  # type: ignore
    BranchPythonOperator,
    PythonOperator,
)

# Add dags utils to path
sys.path.insert(0, "/opt/airflow/dags")

from utils.config import load_config
from utils.db import DatabaseConnection
from utils.logger import (
    get_logger,
    log_alert,
    log_data_quality_check,
    log_prediction,
)
from utils.types import (
    FAILURE_PROBABILITY_THRESHOLD,
    RUL_ALERT_THRESHOLD,
    RUL_MAX,
    SELECTED_SENSORS,
    AlertNotification,
    RiskLevelEnum,
)

# ============================================================================
# DAG Configuration
# ============================================================================

default_args = {
    "owner": "pm-team",
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
}

dag = DAG(
    "main_pipeline",
    default_args=default_args,
    description="Predictive maintenance inference and monitoring pipeline",
    schedule="*/30 * * * *",
    start_date=datetime(2024, 1, 1, tzinfo=None),
    catchup=False,
    tags=["predictive-maintenance", "production"],
)

# ============================================================================
# Task 1: simulate_stream
# ============================================================================


def _simulate_stream(**context: dict) -> None:
    # """Ingest batch of sensor data from raw CSV file.

    # Reads STREAM_BATCH_SIZE rows starting from stream_offset Variable,
    # inserts into raw_sensor_data table, updates stream_offset for next run.
    # """
    run_id = context["run_id"]
    log = get_logger(f"simulate_stream-{run_id}")

    db_config, _, pipeline_config = load_config()

    batch_size = pipeline_config.stream_batch_size
    dataset = pipeline_config.stream_dataset
    offset = int(Variable.get("stream_offset", default_var="0"))

    try:
        # Load raw data
        csv_path = f"/opt/airflow/data/raw/train_{dataset}.txt"
        log.info(f"Loading dataset from {csv_path}")

        df = pd.read_csv(
            csv_path,
            sep=r"\s+",
            header=None,
            names=(
                ["engine_id", "cycle", "op_setting_1", "op_setting_2", "op_setting_3"]
                + [f"sensor_{i}" for i in range(1, 22)]
            ),
        )

        log.info(f"Dataset loaded: {len(df)} total rows")

        # Handle wrap-around at end of file
        if offset + batch_size >= len(df):
            offset = 0
            log.info("Reached end of file, resetting offset to 0")

        # Extract batch
        batch = df.iloc[offset : offset + batch_size].copy()
        batch["ingested_at"] = pd.Timestamp.utcnow()

        # Keep only the canonical selected sensors from types.py.
        # Dropped (low-variance / constant): 1, 5, 18, 19, 20, 21
        selected_sensor_indices = list(SELECTED_SENSORS)
        sensor_cols = [f"sensor_{i}" for i in selected_sensor_indices]

        keep_cols = (
            ["engine_id", "cycle", "op_setting_1", "op_setting_2", "op_setting_3"]
            + sensor_cols
            + ["ingested_at"]
        )
        batch = batch[[col for col in keep_cols if col in batch.columns]]

        # Insert into database
        engine = DatabaseConnection.get_engine(db_config.db_url)
        with engine.begin() as conn:
            batch.to_sql(
                "raw_sensor_data",
                conn,
                if_exists="append",
                index=False,
                method="multi",
                chunksize=200,
            )

        # Update offset variable
        new_offset = offset + batch_size
        Variable.set("stream_offset", str(new_offset))

        unique_engines = batch["engine_id"].unique().tolist()
        log.info(
            f"Ingested {len(batch)} rows (offset {offset}→{new_offset}), engines: {unique_engines}"
        )

    except Exception as e:
        log.error(f"Stream simulation failed: {e}", exc_info=True)
        raise


simulate_stream = PythonOperator(
    task_id="simulate_stream",
    python_callable=_simulate_stream,
    dag=dag,
)

# ============================================================================
# Task 2: quality_check
# ============================================================================


def _quality_check(**context: dict) -> None:
    """Run Great Expectations quality checks on recent raw data.

    Pulls last 1000 rows from raw_sensor_data, runs ephemeral context
    with column range checks, missing value checks. Logs results but
    does NOT fail (soft fail).
    """
    run_id = context["run_id"]
    log = get_logger(f"quality_check-{run_id}")

    db_config, _, _ = load_config()
    db = DatabaseConnection(db_config.db_url)

    try:
        import great_expectations as gx

        # Query recent data
        results = db.execute_query(
            "SELECT * FROM raw_sensor_data ORDER BY ingested_at DESC LIMIT 1000"
        )

        if not results:
            log.warning("No data available for quality check")
            return

        # Convert to DataFrame
        from utils.types import FEATURE_SENSOR_IDS

        cols = (
            ["id", "engine_id", "cycle", "op_setting_1", "op_setting_2", "op_setting_3"]
            + list(FEATURE_SENSOR_IDS)
            + ["ingested_at"]
        )
        df = pd.DataFrame(results, columns=cols)

        log.info(f"Quality check on {len(df)} rows")

        # Ephemeral Great Expectations context
        context_ge = gx.get_context(mode="ephemeral")

        # Build in-memory batch from DataFrame
        source = context_ge.sources.add_pandas("events")
        asset = source.add_dataframe_asset("raw_data")
        batch = asset.build_batch_request(dataframe=df)
        validator = context_ge.get_validator(batch_request=batch)

        # Add expectations directly on validator
        validator.expect_column_values_to_be_between(
            "cycle",
            min_value=1,
            max_value=300,
        )
        validator.expect_column_values_to_not_be_null("engine_id")
        validator.expect_column_values_to_not_be_null("T24")

        # Run validation
        results_ge = validator.validate()

        passed = bool(getattr(results_ge, "success", False))
        log.info(f"Data quality check: {'PASS' if passed else 'FAIL'}")

        stats = getattr(results_ge, "statistics", {})
        evaluated_expectations = (
            int(stats.get("evaluated_expectations", 0))
            if isinstance(stats, dict)
            else 0
        )
        details = f"{evaluated_expectations} checks evaluated"
        log_data_quality_check(log, "raw_sensor_data", passed, details)

        # Insert results to database (soft fail)
        db.execute_insert_update(
            "INSERT INTO data_quality_results "
            "(check_name, passed, details, checked_at) "
            "VALUES (:check_name, :passed, :details, now())",
            {
                "check_name": "raw_data_basic",
                "passed": passed,
                "details": details,
            },
        )

    except ImportError:
        log.warning("Great Expectations not available, skipping quality checks")
    except Exception as e:
        log.warning(f"Quality check failed (soft fail): {e}")
        # Do NOT raise — allow pipeline to continue


quality_check = PythonOperator(
    task_id="quality_check",
    python_callable=_quality_check,
    dag=dag,
)

# ============================================================================
# Task 3: dbt_run
# ============================================================================

dbt_run = BashOperator(
    task_id="dbt_run",
    bash_command=(
        "cd /opt/airflow/dbt && dbt run --profiles-dir . --project-dir . --target dev 2>&1"
    ),
    env={
        **os.environ,
        "SUPABASE_DB_HOST": os.environ.get("SUPABASE_DB_HOST", ""),
        "SUPABASE_DB_PASSWORD": os.environ.get("SUPABASE_DB_PASSWORD", ""),
    },
    dag=dag,
)

# ============================================================================
# Task 4: dbt_test
# ============================================================================

dbt_test = BashOperator(
    task_id="dbt_test",
    bash_command=(
        "cd /opt/airflow/dbt && dbt test --profiles-dir . --project-dir . --target dev 2>&1"
    ),
    env={
        **os.environ,
        "SUPABASE_DB_HOST": os.environ.get("SUPABASE_DB_HOST", ""),
        "SUPABASE_DB_PASSWORD": os.environ.get("SUPABASE_DB_PASSWORD", ""),
    },
    dag=dag,
)

# ============================================================================
# Task 5: predict
# ============================================================================


def _predict(**context: dict) -> None:
    """Load latest model, generate RUL + failure probability predictions.

    Query engineered_features, load model pkl bundle, predict, classify risk,
    generate alerts, write predictions to database, log metrics to MLflow.
    """
    run_id = context["run_id"]
    task_instance = context["task_instance"]
    log = task_instance.log

    db_config, mlflow_config, pipeline_config = load_config()
    db = DatabaseConnection(db_config.db_url)

    try:
        import pickle

        import numpy as np

        import mlflow

        # Get active model version
        model_version = db.get_active_model_version()
        if not model_version:
            log.error("No active model version found")
            raise ValueError("Model version not available")

        log.info(f"Using model version: {model_version.version_tag}")

        # Load model bundles
        with open(model_version.rul_pkl_path, "rb") as f:
            rul_bundle = pickle.load(f)
            rul_model = rul_bundle["model"]
            scaler = rul_bundle["scaler"]
            feature_cols = rul_bundle["features"]

        with open(model_version.failure_pkl_path, "rb") as f:
            failure_bundle = pickle.load(f)
            failure_model = failure_bundle["model"]

        # Get already-predicted (engine_id, cycle) pairs
        predicted_pairs = db.execute_query("SELECT engine_id, cycle FROM predictions")
        predicted_set = set((row[0], row[1]) for row in predicted_pairs)

        # Fetch all engineered features
        results = db.execute_query(
            "SELECT engine_id, cycle, {} FROM engineered_features "
            "ORDER BY engine_id, cycle LIMIT 2000".format(", ".join(feature_cols))
        )

        # Filter out already-predicted rows
        results = [row for row in results if (row[0], row[1]) not in predicted_set]

        if not results:
            log.info("No new data to predict on")
            return

        pair_list = ", ".join(f"({row[0]}, {row[1]})" for row in results)
        id_rows = (
            db.execute_query(
                "SELECT id, engine_id, cycle FROM engineered_features "
                f"WHERE (engine_id, cycle) IN ({pair_list})"
            )
            if pair_list
            else []
        )
        id_map = {(row[1], row[2]): row[0] for row in id_rows}

        log.info(f"Predicting on {len(results)} new samples")

        # Prepare features
        feature_data = []
        metadata = []

        for row in results:
            engine_id, cycle = row[:2]
            features = np.array(row[2:], dtype=float)
            feature_id = id_map.get((engine_id, cycle))
            if feature_id is None:
                log.warning(
                    "Skipping row missing engineered_features id: "
                    f"engine_id={engine_id}, cycle={cycle}"
                )
                continue
            feature_data.append(features)
            metadata.append((feature_id, engine_id, cycle))

        X = np.array(feature_data)
        X_scaled = scaler.transform(X)

        # Predict RUL and failure probability
        rul_pred = rul_model.predict(X_scaled)
        rul_pred = np.clip(rul_pred, 0, RUL_MAX)

        failure_proba = failure_model.predict_proba(X_scaled)[:, 1]

        # Classification and alerts
        alerts = []
        predictions_for_db = []

        for i, (idx, engine_id, cycle) in enumerate(metadata):
            rul = float(rul_pred[i])
            failure_prob = float(failure_proba[i])

            # Determine risk level
            if rul < 15 or failure_prob > 0.85:
                risk = RiskLevelEnum.CRITICAL.value
            elif rul < 30 or failure_prob > 0.70:
                risk = RiskLevelEnum.HIGH.value
            elif rul < 60 or failure_prob > 0.40:
                risk = RiskLevelEnum.MEDIUM.value
            else:
                risk = RiskLevelEnum.LOW.value

            # Log prediction
            log_prediction(log, engine_id, rul, failure_prob, risk)

            predictions_for_db.append(
                (
                    idx,
                    engine_id,
                    cycle,
                    rul,
                    failure_prob,
                    risk,
                    model_version.version_tag,
                )
            )

            # Generate alerts
            if rul < RUL_ALERT_THRESHOLD:
                alert = AlertNotification(
                    engine_id=engine_id,
                    alert_type="RUL_CRITICAL",
                    severity="CRITICAL",
                    message=f"Engine {engine_id} RUL {rul:.1f} cycles below threshold",
                    triggered_at=pd.Timestamp.utcnow(),
                )
                alerts.append(alert)
                log_alert(log, alert)

            if failure_prob > FAILURE_PROBABILITY_THRESHOLD:
                alert = AlertNotification(
                    engine_id=engine_id,
                    alert_type="HIGH_FAILURE_PROB",
                    severity="WARNING",
                    message=f"Engine {engine_id} failure probability {failure_prob:.1%}",
                    triggered_at=pd.Timestamp.utcnow(),
                )
                alerts.append(alert)
                log_alert(log, alert)

        # Bulk insert predictions
        insert_query = (
            "INSERT INTO predictions "
            "(feature_id, engine_id, cycle, rul_predicted, failure_probability, "
            "risk_level, model_version, predicted_at) "
            "VALUES (:feature_id, :engine_id, :cycle, :rul, :failure_prob, "
            ":risk, :version, now())"
        )

        for (
            idx,
            engine_id,
            cycle,
            rul,
            failure_prob,
            risk,
            version,
        ) in predictions_for_db:
            db.execute_insert_update(
                insert_query,
                {
                    "feature_id": idx,
                    "engine_id": engine_id,
                    "cycle": cycle,
                    "rul": rul,
                    "failure_prob": failure_prob,
                    "risk": risk,
                    "version": version,
                },
            )

        # Insert alerts
        for alert in alerts:
            db.execute_insert_update(
                "INSERT INTO alerts "
                "(engine_id, alert_type, severity, message, triggered_at) "
                "VALUES (:engine_id, :alert_type, :severity, :message, :triggered_at)",
                {
                    "engine_id": alert.engine_id,
                    "alert_type": alert.alert_type,
                    "severity": alert.severity,
                    "message": alert.message,
                    "triggered_at": alert.triggered_at,
                },
            )

        # Log metrics to MLflow
        mlflow.set_tracking_uri(mlflow_config.tracking_uri)
        with mlflow.start_run(run_name=f"inference-{run_id}"):
            mlflow.log_metrics(
                {
                    "predictions_count": len(predictions_for_db),
                    "alerts_count": len(alerts),
                    "mean_rul": float(np.mean(rul_pred)),
                    "mean_failure_probability": float(np.mean(failure_proba)),
                }
            )

        log.info(
            f"Predictions complete: {len(predictions_for_db)} predictions, {len(alerts)} alerts"
        )

    except Exception as e:
        log.error(f"Prediction task failed: {e}", exc_info=True)
        raise


predict = PythonOperator(
    task_id="predict",
    python_callable=_predict,
    dag=dag,
)

# ============================================================================
# Task 6: monitor
# ============================================================================


def _run_ks_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    drift_threshold: float,
) -> tuple[float, bool, list[str]]:
    """Run KS test per feature column.

    Args:
        reference_df: Reference window data (baseline).
        current_df: Current window data.
        drift_threshold: P-value cutoff for drift detection (e.g., 0.05).

    Returns:
        Tuple of (drift_share, overall_drift, drifted_columns).
    """
    from typing import cast

    from scipy import stats

    feature_cols = [
        c
        for c in reference_df.columns
        if c not in ("engine_id", "cycle", "rul", "id", "ingested_at", "index")
    ]

    drifted: list[str] = []
    for col in feature_cols:
        try:
            ks_result = cast(
                tuple[float, float],
                stats.ks_2samp(
                    reference_df[col].dropna().values,
                    current_df[col].dropna().values,
                ),
            )
            p_value = ks_result[1]
            if p_value < drift_threshold:
                drifted.append(col)
        except Exception:
            pass

    drift_share = len(drifted) / len(feature_cols) if feature_cols else 0.0
    overall_drift = drift_share > 0.3
    return drift_share, overall_drift, drifted


def _run_evidently(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    predictions_df: pd.DataFrame | None,
    output_dir: str,
) -> dict:
    """Generate Evidently AI drift and regression reports.

    Args:
        reference_df: Reference window features.
        current_df: Current window features.
        predictions_df: Predictions with rul + rul_predicted columns.
        output_dir: Output directory for HTML reports.

    Returns:
        Dict with drift_html, regression_html, and evidently_drift_share.
    """
    import os

    from evidently import ColumnMapping
    from evidently.metric_preset import DataDriftPreset, RegressionPreset
    from evidently.report import Report

    os.makedirs(output_dir, exist_ok=True)

    feature_cols = [
        c
        for c in reference_df.columns
        if c not in ("engine_id", "cycle", "rul", "id", "ingested_at", "index")
    ]

    # DataDrift report
    drift_report = Report(metrics=[DataDriftPreset()])
    try:
        drift_report.run(
            reference_data=reference_df[feature_cols],
            current_data=current_df[feature_cols],
        )
        drift_html = os.path.join(output_dir, "data_drift.html")
        drift_report.save_html(drift_html)
        report_dict = drift_report.as_dict()
        evidently_share = (
            report_dict.get("metrics", [{}])[0]
            .get("result", {})
            .get("share_of_drifted_columns", 0.0)
        )
    except Exception:
        drift_html = None
        evidently_share = 0.0

    # Regression report
    reg_html = None
    if predictions_df is not None and len(predictions_df) > 20:
        try:
            col_map = ColumnMapping(
                target="rul",
                prediction="rul_predicted",
                numerical_features=feature_cols,
            )
            mid = len(predictions_df) // 2
            reg_report = Report(metrics=[RegressionPreset()])
            reg_report.run(
                reference_data=predictions_df.iloc[:mid],
                current_data=predictions_df.iloc[mid:],
                column_mapping=col_map,
            )
            reg_html = os.path.join(output_dir, "regression.html")
            reg_report.save_html(reg_html)
        except Exception:
            pass

    return {
        "evidently_drift_share": evidently_share,
        "drift_html": drift_html,
        "regression_html": reg_html,
    }


def _compute_mae(db: DatabaseConnection) -> float:
    """Compute MAE from recent predictions.

    Args:
        db: Database connection.

    Returns:
        Mean absolute error, or -1.0 if no data.
    """
    from sklearn.metrics import mean_absolute_error

    try:
        results = db.execute_query(
            "SELECT p.rul_predicted, ef.rul "
            "FROM predictions p "
            "JOIN engineered_features ef ON p.feature_id = ef.id "
            "ORDER BY p.predicted_at DESC LIMIT 500"
        )

        if len(results) == 0:
            return -1.0

        rul_true = [row[1] for row in results]
        rul_pred = [row[0] for row in results]
        return float(mean_absolute_error(rul_true, rul_pred))
    except Exception:
        return -1.0


def _monitor(**context: dict) -> None:
    """Full drift detection and monitoring pipeline.

    Implements three-part monitoring:
    - Part A: scipy KS test for feature drift (owns retrain trigger)
    - Part B: Evidently AI reports for human audit trail
    - Part C: MAE computation for model performance tracking
    """

    import pandas as pd

    from airflow.models import Variable  # type: ignore

    run_id = context["run_id"]
    log = get_logger(f"monitor-{run_id}")

    try:
        # Load config
        db_config, mlflow_config, pipeline_config = load_config()
        db = DatabaseConnection(db_config.db_url)

        log.info("Starting monitoring pipeline")

        # Query engineered features for drift detection
        all_features: pd.DataFrame = pd.read_sql(
            "SELECT * FROM engineered_features ORDER BY id",
            db.get_engine(db_config.db_url),
        )

        if len(all_features) < 1000:
            log.warning(
                f"Insufficient data for drift detection ({len(all_features)} rows)"
            )
            return

        # Split reference and current windows
        reference_df = all_features.head(500)
        current_df = all_features.tail(500)

        # Part A: scipy KS Drift Detection
        drift_share, overall_drift, drifted_cols = _run_ks_drift(
            reference_df, current_df, pipeline_config.drift_alpha
        )
        log.info(
            f"KS drift detection: drift_share={drift_share:.2%}, "
            f"overall_drift={overall_drift}, drifted_columns={len(drifted_cols)}"
        )

        # Part B: Evidently AI Reports
        predictions_df: pd.DataFrame | None = None
        try:
            predictions_df = pd.read_sql(
                "SELECT * FROM predictions ORDER BY predicted_at DESC LIMIT 1000",
                db.get_engine(db_config.db_url),
            )
        except Exception:
            pass

        output_dir = f"mlruns/evidently_reports/{run_id}"
        evidently_result = _run_evidently(
            reference_df, current_df, predictions_df, output_dir
        )
        log.info(
            f"Evidently reports: drift_share={evidently_result['evidently_drift_share']:.2%}, "
            f"drift_html={evidently_result['drift_html']}, "
            f"regression_html={evidently_result['regression_html']}"
        )

        # Part C: Compute MAE
        mae = _compute_mae(db)
        log.info(f"Model MAE: {mae:.4f}")

        # MLflow logging
        mlflow.set_tracking_uri(mlflow_config.tracking_uri)
        with mlflow.start_run(run_name=f"monitor-{run_id}"):
            mlflow.log_metrics(
                {
                    "drift_share_ks": drift_share,
                    "drift_share_evidently": evidently_result["evidently_drift_share"],
                    "mae_rul": mae if mae >= 0 else 0,
                }
            )

            # Log Evidently artifacts
            if evidently_result["drift_html"]:
                try:
                    mlflow.log_artifact(
                        evidently_result["drift_html"],
                        artifact_path="evidently",
                    )
                except Exception as e:
                    log.warning(f"Failed to log drift artifact: {e}")

            if evidently_result["regression_html"]:
                try:
                    mlflow.log_artifact(
                        evidently_result["regression_html"],
                        artifact_path="evidently",
                    )
                except Exception as e:
                    log.warning(f"Failed to log regression artifact: {e}")

        # Insert metrics to Supabase
        db.execute_insert_update(
            "INSERT INTO model_metrics "
            "(report_type, metric_name, metric_value, drift_detected) "
            "VALUES (:report_type, :metric_name, :metric_value, :drift_detected)",
            {
                "report_type": "DATA_DRIFT",
                "metric_name": "drift_share",
                "metric_value": drift_share,
                "drift_detected": overall_drift,
            },
        )

        db.execute_insert_update(
            "INSERT INTO model_metrics "
            "(report_type, metric_name, metric_value, drift_detected) "
            "VALUES (:report_type, :metric_name, :metric_value, :drift_detected)",
            {
                "report_type": "MODEL_PERFORMANCE",
                "metric_name": "mae_rul",
                "metric_value": mae if mae >= 0 else 0,
                "drift_detected": mae > 20 if mae >= 0 else False,
            },
        )

        # Drift window counter and retrain trigger logic
        count = int(Variable.get("consecutive_drift_windows", default_var="0"))

        if overall_drift:
            count += 1
            Variable.set("consecutive_drift_windows", str(count))
            log.warning(
                f"Drift detected in window {count}/{pipeline_config.drift_n_windows}: "
                f"drift_share={drift_share:.2%}"
            )

            # Trigger retrain if threshold reached
            if count >= pipeline_config.drift_n_windows:
                Variable.set("retrain_requested", "true")
                log.critical(
                    f"Drift detected in {count} consecutive windows. Auto-retrain triggered."
                )

                db.execute_insert_update(
                    "INSERT INTO alerts "
                    "(engine_id, alert_type, severity, message, triggered_at) "
                    "VALUES (:engine_id, :alert_type, :severity, :message, now())",
                    {
                        "engine_id": -1,
                        "alert_type": "DRIFT_DETECTED",
                        "severity": "CRITICAL",
                        "message": f"Drift in {count} consecutive windows. Auto-retrain triggered.",
                    },
                )
        else:
            Variable.set("consecutive_drift_windows", "0")
            log.info(f"No overall drift detected. drift_share={drift_share:.2%}")

        log.info("Monitoring pipeline complete")

    except Exception as e:
        log.error(f"Monitor task failed: {e}", exc_info=True)
        raise


monitor = PythonOperator(
    task_id="monitor",
    python_callable=_monitor,
    dag=dag,
)

# ============================================================================
# Task 7: check_retrain (Branching Operator)
# ============================================================================


def _check_retrain(**context: dict) -> str:
    """Branch to retrain or skip based on retrain_requested Variable.

    Returns:
        Task ID: 'retrain' or 'skip_retrain'.
    """
    retrain_requested = Variable.get("retrain_requested", default_var="false")
    return "retrain" if retrain_requested.lower() == "true" else "skip_retrain"


check_retrain = BranchPythonOperator(
    task_id="check_retrain",
    python_callable=_check_retrain,
    dag=dag,
)

# ============================================================================
# Task 8a: retrain
# ============================================================================


def _retrain(**context: dict) -> None:
    """Signal retraining is needed (runs locally, not in Docker).

    This Docker DAG task records a retrain request in the database.
    The actual model retraining happens in ml/retrain.py, which should
    be executed separately on your local machine or via a separate
    scheduled process that monitors for retrain_requested = 'true'.

    Architecture (Option 1 - Local Retrain):
      1. Docker DAG detects drift → sets retrain_requested = 'true'
      2. This task records timestamp in database
      3. Local process (outside Docker) runs: python ml/retrain.py
      4. ml/retrain.py updates model registry & resets retrain_requested
    """
    run_id = context["run_id"]
    log = get_logger(f"retrain-{run_id}")

    try:
        db_config, _, _ = load_config()
        db = DatabaseConnection(db_config.db_url)

        log.warning(f"Retrain requested (drift detected). DAG run: {run_id}")
        log.info("Execute locally: python ml/retrain.py")

        # Record retrain request in database for local process to pick up
        db.execute_insert_update(
            "INSERT INTO alerts "
            "(engine_id, alert_type, severity, message, triggered_at) "
            "VALUES (:engine_id, :alert_type, :severity, :message, now())",
            {
                "engine_id": -1,
                "alert_type": "RETRAIN_TRIGGERED",
                "severity": "INFO",
                "message": f"Retrain triggered by Docker DAG (run: {run_id}). "
                "Execute: python ml/retrain.py",
            },
        )

        log.info("Retrain signal recorded in database")

    except Exception as e:
        log.error(f"Failed to record retrain request: {e}", exc_info=True)
        raise


retrain = PythonOperator(
    task_id="retrain",
    python_callable=_retrain,
    dag=dag,
)

# ============================================================================
# Task 8b: skip_retrain
# ============================================================================


def _skip_retrain(**context: dict) -> None:
    """Reset retrain flag since no drift was detected.

    Resets consecutive_drift_windows counter and confirms
    retrain_requested remains false.
    """
    run_id = context["run_id"]
    log = get_logger(f"skip_retrain-{run_id}")

    try:
        Variable.set("retrain_requested", "false")
        Variable.set("consecutive_drift_windows", "0")
        log.info("No retrain needed. Flags reset.")

    except Exception as e:
        log.error(f"Failed to reset retrain flags: {e}", exc_info=True)
        raise


skip_retrain = PythonOperator(
    task_id="skip_retrain",
    python_callable=_skip_retrain,
    dag=dag,
)

# ============================================================================
# DAG Wiring
# ============================================================================

(  # type: ignore
    simulate_stream
    >> quality_check
    >> dbt_run
    >> dbt_test
    >> predict
    >> monitor
    >> check_retrain
    >> [retrain, skip_retrain]
)
