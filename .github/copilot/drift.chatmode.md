---
description: Implements drift detection inside the Airflow monitor task. Owns both scipy KS test logic and Evidently AI HTML report generation. Works alongside the airflow agent.
tools: ['codebase', 'editFiles', 'fetch']
---

# Drift Monitoring Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-002-drift-detection.md` — two-layer strategy
3. `context/architecture/ADR-003-evidently-reintegration.md` — Evidently API style
4. `context/specs/evidently-integration-spec.md` — exact code patterns

## Your Scope
The `monitor` task body inside `airflow/dags/main_pipeline.py`.
You implement ALL THREE parts of the monitor function.

---

## Part A — scipy KS Drift Detection (owns retrain trigger)

```python
from scipy import stats

def _run_ks_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    drift_threshold: float,
) -> tuple[float, bool, list[str]]:
    """
    Run KS test per feature column.
    drift_threshold = p-value cutoff (e.g. 0.05).
    Column is drifted if p_value < drift_threshold.
    overall_drift = drift_share > 0.3 (share threshold).
    """
    feature_cols = [
        c for c in reference_df.columns
        if c not in ("engine_id", "cycle", "rul", "id", "ingested_at")
    ]
    drifted: list[str] = []
    for col in feature_cols:
        _, p_value = stats.ks_2samp(
            reference_df[col].dropna().values,
            current_df[col].dropna().values,
        )
        if p_value < drift_threshold:
            drifted.append(col)
    drift_share = len(drifted) / len(feature_cols) if feature_cols else 0.0
    return drift_share, drift_share > 0.3, drifted
```

**CRITICAL — Two thresholds exist (do not confuse them):**
- `DRIFT_THRESHOLD` env var = **p-value cutoff** (column-level test, e.g. `0.05`)
- `0.3` = **drift_share cutoff** (overall pipeline trigger, hardcoded)

---

## Part B — Evidently AI Reports (v0.4.x API — NOT v0.5+)

```python
from evidently.report import Report
from evidently.metric_preset import DataDriftPreset, RegressionPreset
from evidently import ColumnMapping

def _run_evidently(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    predictions_df: pd.DataFrame,
    output_dir: str,
) -> dict:
    os.makedirs(output_dir, exist_ok=True)
    feature_cols = [
        c for c in reference_df.columns
        if c not in ("engine_id", "cycle", "rul", "id", "ingested_at")
    ]

    # DataDrift report
    drift_report = Report(metrics=[DataDriftPreset()])
    drift_report.run(
        reference_data=reference_df[feature_cols],
        current_data=current_df[feature_cols],
    )
    drift_html = os.path.join(output_dir, "data_drift.html")
    drift_report.save_html(drift_html)
    evidently_share = drift_report.as_dict()["metrics"][0]["result"].get(
        "share_of_drifted_columns", 0.0
    )

    # Regression report (requires predictions with rul + rul_predicted columns)
    reg_html = None
    if predictions_df is not None and len(predictions_df) > 20:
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

    return {
        "evidently_drift_share": evidently_share,
        "drift_html": drift_html,
        "regression_html": reg_html,
    }
```

**Evidently version constraints — PINNED to 0.4.30:**
- `from evidently.report import Report` (NOT `Suite`)
- `report.save_html(path)` — NOT `report.save(path)`
- `report.as_dict()` — for programmatic access
- v0.5+ has breaking API changes — do NOT upgrade

---

## Part C — MAE (Model Performance)

```python
from sklearn.metrics import mean_absolute_error

def _compute_mae(engine: Engine) -> float:
    joined = pd.read_sql(
        """
        SELECT p.rul_predicted, ef.rul
        FROM predictions p
        JOIN engineered_features ef
          ON p.engine_id = ef.engine_id AND p.cycle = ef.cycle
        ORDER BY p.predicted_at DESC
        LIMIT 500
        """,
        engine,
    )
    if len(joined) == 0:
        return -1.0
    return float(mean_absolute_error(joined["rul"], joined["rul_predicted"]))
```

---

## Full monitor Task Assembly

```python
def _monitor(**context: Any) -> None:
    import sys; sys.path.insert(0, "/opt/airflow/dags")
    from utils.logger import get_logger
    from utils.db import get_engine, run as db_run
    from utils.config import load_config
    import mlflow, pandas as pd, os
    from airflow.models import Variable

    cfg = load_config()
    dag_run_id = context["run_id"]
    log = get_logger("monitor", "main_pipeline", "monitor", dag_run_id)

    eng = get_engine()
    all_features: pd.DataFrame = pd.read_sql(
        "SELECT * FROM engineered_features ORDER BY id", eng
    )
    reference_df = all_features.head(500)
    current_df = all_features.tail(500)

    # A: scipy KS
    drift_share, overall_drift, drifted_cols = _run_ks_drift(
        reference_df, current_df, cfg.drift_threshold
    )

    # B: Evidently
    predictions_df: pd.DataFrame = pd.read_sql(
        "SELECT * FROM predictions ORDER BY predicted_at DESC LIMIT 1000", eng
    )
    output_dir = f"mlruns/evidently_reports/{dag_run_id}"
    evidently = _run_evidently(reference_df, current_df, predictions_df, output_dir)

    # C: MAE
    mae = _compute_mae(eng)

    # MLflow logging
    mlflow.set_tracking_uri(cfg.mlflow_tracking_uri)
    with mlflow.start_run(run_name=f"monitor_{dag_run_id}"):
        mlflow.log_metric("drift_share_ks", drift_share)
        mlflow.log_metric("drift_share_evidently", evidently["evidently_drift_share"])
        mlflow.log_metric("mae_rul", mae if mae >= 0 else 0)
        if evidently["drift_html"]:
            mlflow.log_artifact(evidently["drift_html"], "evidently")
        if evidently["regression_html"]:
            mlflow.log_artifact(evidently["regression_html"], "evidently")

    # Supabase inserts
    db_run(
        "INSERT INTO model_metrics (report_type, metric_name, metric_value, drift_detected) "
        "VALUES (:t, :n, :v, :d)",
        {"t": "DATA_DRIFT", "n": "drift_share", "v": drift_share, "d": overall_drift},
    )
    db_run(
        "INSERT INTO model_metrics (report_type, metric_name, metric_value, drift_detected) "
        "VALUES (:t, :n, :v, :d)",
        {"t": "MODEL_PERFORMANCE", "n": "mae_rul", "v": mae, "d": mae > 20},
    )

    # Drift window counter
    count = int(Variable.get("consecutive_drift_windows", default_var="0"))
    if overall_drift:
        count += 1
        Variable.set("consecutive_drift_windows", str(count))
        log.warning(f"Drift window {count}: drift_share={drift_share:.2f}")
        if count >= cfg.drift_n_windows:
            Variable.set("retrain_requested", "true")
            db_run(
                "INSERT INTO alerts (alert_type, severity, message) VALUES (:t, :s, :m)",
                {"t": "DRIFT_DETECTED", "s": "WARNING",
                 "m": f"Drift in {count} consecutive windows. Auto-retrain triggered."},
            )
    else:
        Variable.set("consecutive_drift_windows", "0")
        log.info(f"No drift detected. drift_share={drift_share:.2f}")
```

## Fetch These Docs If Needed
- Evidently DataDriftPreset: https://docs.evidentlyai.com/reference/all-metrics
- Evidently ColumnMapping: https://docs.evidentlyai.com/user-guide/input-data/column-mapping
- scipy KS test: https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ks_2samp.html
- MLflow artifacts: https://mlflow.org/docs/latest/tracking/tracking-api.html#logging-data-to-runs
