# ADR-003 — Evidently AI Reintegration

**Status:** Accepted  
**Date:** 2025-01  

---

## Context

Evidently AI was removed from the stack in a prior iteration when MLflow was added, under the assumption that MLflow's metric tracking superseded Evidently's drift reports. This was incorrect — the tools serve complementary purposes.

## Decision

Re-add Evidently AI (`evidently==0.4.30`) to the stack alongside MLflow.

### Where Evidently is Used

**File:** `airflow/dags/main_pipeline.py` — `monitor` task

```python
from evidently.report import Report
from evidently.metric_preset import DataDriftPreset, RegressionPreset

# Data drift report
drift_report = Report(metrics=[DataDriftPreset()])
drift_report.run(reference_data=reference_df, current_data=current_df)
drift_report.save_html(f"mlruns/evidently_reports/{dag_run_id}/data_drift.html")
mlflow.log_artifact(f"mlruns/evidently_reports/{dag_run_id}/data_drift.html")

# Regression performance report  
reg_report = Report(metrics=[RegressionPreset()])
reg_report.run(
    reference_data=reference_pred_df,
    current_data=current_pred_df,
    column_mapping=column_mapping  # maps target="rul", prediction="rul_predicted"
)
reg_report.save_html(f"mlruns/evidently_reports/{dag_run_id}/regression.html")
mlflow.log_artifact(f"mlruns/evidently_reports/{dag_run_id}/regression.html")
```

### ColumnMapping for RegressionPreset
```python
from evidently import ColumnMapping
column_mapping = ColumnMapping(
    target="rul",
    prediction="rul_predicted",
    numerical_features=[...feature cols...]
)
```

### Dashboard integration
- Streamlit dashboard does NOT render Evidently HTML inline (iframe issues in Community Cloud)
- Instead: dashboard links to MLflow UI artifacts page for the latest run
- `st.markdown(f"[View Drift Report]({mlflow_url}/experiments/.../artifacts/data_drift.html)")`

## Consequences
- `evidently==0.4.30` in `airflow/requirements.txt`
- Docker image rebuild required after adding dependency
- `mlruns/evidently_reports/` must be in `.gitignore`
- CI workflow does NOT run Evidently (no DB connection in CI)
- Evidently version pinned to `0.4.30` — v0.5+ has breaking API changes
