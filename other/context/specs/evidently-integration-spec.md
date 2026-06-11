# Evidently AI Integration Specification

> See also: ADR-003 for the decision rationale.

## Package
```
evidently==0.4.30
```
Add to `airflow/requirements.txt`. Pin to `0.4.x` — v0.5+ has breaking changes.

## Import Pattern (inside monitor task)
```python
from evidently.report import Report
from evidently.metric_preset import DataDriftPreset, RegressionPreset
from evidently import ColumnMapping
```

## Data Drift Report
```python
def run_evidently_drift(
    reference_df: pd.DataFrame,
    current_df: pd.DataFrame,
    output_dir: str,
    dag_run_id: str,
) -> dict:
    """
    Generate Evidently DataDriftPreset report.
    
    Args:
        reference_df: First 500 rows of engineered_features (training reference)
        current_df: Last 500 rows of engineered_features (current production)
        output_dir: Directory to save HTML/JSON reports
        dag_run_id: Used for file naming and MLflow artifact path
    
    Returns:
        dict with keys: drift_share (float), drifted_features (list[str])
    """
    os.makedirs(output_dir, exist_ok=True)
    
    report = Report(metrics=[DataDriftPreset()])
    report.run(reference_data=reference_df, current_data=current_df)
    
    html_path = os.path.join(output_dir, "data_drift.html")
    json_path = os.path.join(output_dir, "data_drift.json")
    report.save_html(html_path)
    report.save_json(json_path)
    
    # Extract summary from JSON
    result = report.as_dict()
    drift_summary = result["metrics"][0]["result"]
    return {
        "drift_share": drift_summary["share_of_drifted_columns"],
        "drifted_features": [
            col for col, data in drift_summary["drift_by_columns"].items()
            if data["drift_detected"]
        ]
    }
```

## Regression Performance Report
```python
def run_evidently_regression(
    predictions_df: pd.DataFrame,
    output_dir: str,
) -> None:
    """
    Generate Evidently RegressionPreset report.
    predictions_df must have columns: rul (actual), rul_predicted
    Split into reference (first half) and current (second half).
    """
    column_mapping = ColumnMapping(
        target="rul",
        prediction="rul_predicted",
        numerical_features=[c for c in predictions_df.columns 
                            if c not in ("rul", "rul_predicted", "engine_id", "cycle")]
    )
    
    mid = len(predictions_df) // 2
    reference = predictions_df.iloc[:mid]
    current = predictions_df.iloc[mid:]
    
    report = Report(metrics=[RegressionPreset()])
    report.run(
        reference_data=reference,
        current_data=current,
        column_mapping=column_mapping
    )
    report.save_html(os.path.join(output_dir, "regression.html"))
```

## MLflow Artifact Logging
```python
# Inside monitor task, after evidently reports generated:
with mlflow.start_run(run_name=f"monitor_{dag_run_id}") as run:
    mlflow.log_artifact(os.path.join(output_dir, "data_drift.html"), "evidently")
    mlflow.log_artifact(os.path.join(output_dir, "regression.html"), "evidently")
    mlflow.log_metric("evidently_drift_share", evidently_result["drift_share"])
```

## What Evidently Does NOT Do (scope boundary)
- Does NOT trigger retraining (scipy + Variable counter owns that)
- Does NOT write to Supabase (MLflow metrics go to Supabase via monitor task)
- Does NOT run in CI (no DB connection available)
- Does NOT replace the scipy KS test loop

## .gitignore additions
```
mlruns/evidently_reports/
```
