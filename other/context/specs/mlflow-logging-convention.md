# MLflow Logging Convention

**Status**: Mandatory for all model runs  
**Updated**: 2025-01  
**Enforced in**: `ml/train.py`, `ml/retrain.py`, Dashboard

---

## Overview

This document defines the **exact logging format** for MLflow runs in the Predictive Maintenance Pipeline. All model runs (training, retraining, evaluation) MUST follow this convention to ensure:

1. **Reproducibility** — Same params/metrics = same model
2. **Auditability** — Clear lineage: which data → which run → which version
3. **Dashboard Integration** — Streamlit reads descriptions, metrics, model registry
4. **Drift Detection** — MLflow artifacts compared during monitoring
5. **CI/CD** — GitHub Actions can validate model quality gates

---

## Run Naming Convention

### Format
```
{model_type}-{dataset_scope}-{training_context}-{timestamp}
```

### Examples

**Initial Training (local)**:
```
ensemble-v1-all-fd-local-2025-01-15T09:30:45
```

**Retraining (via Airflow)**:
```
ensemble-v1-all-fd-airflow-dag-2025-01-15T10:15:22
```

**Validation Only (test set)**:
```
ensemble-v1-validation-only-2025-01-15T11:45:10
```

### Components

| Component | Values | Purpose |
|---|---|---|
| `{model_type}` | `ensemble-v1`, `ensemble-v2`, `lstm-v1` | Identifies model architecture |
| `{dataset_scope}` | `all-fd`, `fd001-only`, `fd-train-subset` | Which CMAPSS datasets used |
| `{training_context}` | `local`, `airflow-dag`, `validation-only` | Where/how run was triggered |
| `{timestamp}` | ISO-8601 with T separator | Unique sort key |

---

## Run Description (1 Required Field)

The **Description** field in MLflow is visible in the UI and dashboards. It MUST include:

1. **Model summary** (1 line): Architecture + key hyperparams
2. **Data summary** (1 line): Size + datasets + train/test split ratio
3. **Intended purpose** (1 line): Training/retraining/validation reason

### Template
```
{model_architecture}. Trained on {n_samples_train} samples 
({datasets}), {n_engines} engines. Test size: {test_ratio}. 
Purpose: {reason}.
```

### Example
```
Ensemble (RF70%+Ridge30%). Trained on 140,079 samples 
(FD001+FD002+FD003+FD004), 208 engines. Test size: 0.20. 
Purpose: Initial production baseline.
```

### Counter-Example ❌
```
model training run  ← Too vague
```

---

## Parameters (mlflow.log_params)

**All hyperparameters relevant to model training and inference MUST be logged.**

### Mandatory Params (All Runs)

```python
mlflow.log_params({
    # Model architecture
    "model_type": "ensemble",
    "base_model_1": "RandomForestRegressor",
    "base_model_2": "Ridge",
    "weight_rf": 0.7,
    "weight_ridge": 0.3,
    
    # Training data composition
    "training_samples": 140079,
    "training_engines": 208,
    "training_datasets": "FD001+FD002+FD003+FD004",
    "test_samples": 20145,
    "test_engines": 85,
    "test_split_ratio": 0.20,
    
    # Feature engineering
    "n_features_engineered": 105,
    "sensor_dropped_list": "1,5,6,10,16,18,19",
    "sensors_kept": "2,3,4,7,8,9,11,12,13,14,15,17,20,21",
    "feature_scaling": "StandardScaler",
    
    # Hyperparameters for RandomForest
    "rf_n_estimators": 200,
    "rf_max_depth": 20,
    "rf_min_samples_split": 5,
    "rf_random_state": 42,
    
    # Hyperparameters for Ridge
    "ridge_alpha": 1.0,
    
    # Model behavior
    "rul_normalization": "per_engine",
    "rul_cap": 125,
})
```

### Optional Params (As Applicable)

```python
# For retraining runs with Optuna:
"optuna_n_trials": 20,
"optuna_best_trial_number": 15,

# For validation-only runs:
"validation_engine_ids": "1,2,3,5,10",

# For A/B testing:
"baseline_model_version": "ensemble-v1",
"challenger_model_version": "ensemble-v2",
```

### Param Value Types

- **String**: `"FD001+FD002+FD003+FD004"` (quoted)
- **Number**: `0.7`, `200`, `42` (unquoted)
- **Boolean**: `"true"`, `"false"` (always string in MLflow API)
- **List**: Comma-separated string: `"1,5,6,10,16,18,19"`

---

## Metrics (mlflow.log_metrics)

**All metrics MUST be logged on test/holdout data. Training metrics optional but not recommended.**

### Mandatory Metrics (RUL Regressor)

```python
mlflow.log_metrics({
    # Regression: RUL Prediction
    "mae_rul": 0.1307,              # Mean Absolute Error
    "rmse_rul": 0.1623,             # Root Mean Squared Error
    "r2_rul": 0.6839,               # Coefficient of Determination
    "mape_rul": 0.0952,             # Mean Absolute Percentage Error (optional)
    
    # Relative error (normalized by RUL range [0,1])
    "normalized_mae_rul": 0.1307,
})
```

### Mandatory Metrics (Failure Classifier)

```python
mlflow.log_metrics({
    # Classification: Failure Probability
    "auc_failure": 0.8504,          # ROC-AUC score
    "f1_failure": 0.5980,           # F1 score (balanced harmonic mean)
    "precision_failure": 0.6200,    # TP / (TP + FP)
    "recall_failure": 0.5800,       # TP / (TP + FN)
    "accuracy_failure": 0.8123,     # Overall accuracy
})
```

### Optional Metrics (Performance / Runtime)

```python
mlflow.log_metrics({
    "inference_time_ms": 12.3,      # Per-sample latency
    "training_time_sec": 245.67,    # Wall-clock training time
    "model_size_mb": 15.2,          # Serialized model size
    "feature_extraction_time_sec": 45.30,
})
```

### Metric Logging in Code

```python
import mlflow

mlflow.start_run(run_name="ensemble-v1-all-fd-local-2025-01-15T09:30:45")
mlflow.set_tag("stage", "production")

# Log all params first
mlflow.log_params({...})

# Log metrics with step index (optional, for tracking across epochs/folds)
mlflow.log_metrics(test_metrics)  # step=0 by default

mlflow.end_run()
```

---

## Artifacts (mlflow.log_artifact)

**Artifacts are serialized objects saved to the MLflow artifact store.**

### Mandatory Artifacts (All Runs)

1. **RUL Model Bundle** (`rul_model_ensemble-v1.pkl`)
   ```python
   # ZIP bundle: {model, scaler_metadata}
   rul_bundle = {
       "model": ensemble_regressor,         # scikit-learn Pipeline or custom
       "scaler_params": scaler.get_params(),
       "training_data_stats": {
           "mean": train_means,
           "std": train_stds,
       },
   }
   mlflow.log_artifact("rul_model_ensemble-v1.pkl", artifact_path="models")
   ```

2. **Failure Model Bundle** (`failure_model_ensemble-v1.pkl`)
   ```python
   # ZIP bundle: {model, scaler_metadata}
   failure_bundle = {
       "model": ensemble_classifier,
       "scaler_params": scaler.get_params(),
       "threshold": 0.5,                   # Decision boundary
   }
   mlflow.log_artifact("failure_model_ensemble-v1.pkl", artifact_path="models")
   ```

3. **Feature Names / Schema** (`feature_names.json`)
   ```json
   {
       "version": "ensemble-v1",
       "n_features": 105,
       "feature_names": [
           "sensor_2_mean_window_10",
           "sensor_3_std_window_20",
           ...
       ],
       "expected_input_shape": [105],
       "output_rul_range": [0, 1],
       "output_failure_range": [0, 1]
   }
   ```

4. **Scaler Artifact** (`scaler_ensemble-v1.pkl`)
   ```python
   # Fitted StandardScaler (training set statistics only)
   mlflow.log_artifact("scaler_ensemble-v1.pkl", artifact_path="scalers")
   ```

### Optional Artifacts (As Applicable)

5. **Feature Importance** (`feature_importance.json`)
   ```json
   {
       "method": "RandomForest.feature_importances_",
       "top_10_features": [
           {"name": "sensor_2_rolling_mean_10", "importance": 0.0234},
           ...
       ]
   }
   ```

6. **Confusion Matrix Plot** (`confusion_matrix.png`)
   ```python
   import matplotlib.pyplot as plt
   fig, ax = plt.subplots()
   # ... plot confusion matrix
   mlflow.log_figure(fig, "plots/confusion_matrix.png")
   ```

7. **Predictions JSON** (`test_predictions.json`)
   ```json
   {
       "engine_ids": [1, 2, 3, ...],
       "cycles": [10, 20, 30, ...],
       "rul_true": [0.5, 0.7, 0.3, ...],
       "rul_predicted": [0.52, 0.68, 0.31, ...],
       "failure_true": [0, 1, 0, ...],
       "failure_predicted": [0, 1, 0, ...],
       "failure_probability": [0.15, 0.92, 0.08, ...]
   }
   ```

---

## Tags (mlflow.set_tag, mlflow.set_tags)

**Tags are key-value metadata for filtering and organization.**

### Mandatory Tags (All Runs)

```python
mlflow.set_tags({
    "stage": "production",              # or "development", "validation"
    "dataset_scope": "all-fd",
    "model_version": "ensemble-v1",
    "training_trigger": "manual",       # or "airflow-dag", "scheduled", "drift"
    "data_quality_pass": "true",         # Boolean: always string
})
```

### Optional Tags (As Applicable)

```python
mlflow.set_tags({
    "author": "ml-pipeline",
    "git_commit": "abc123def456",
    "baseline_comparison": "ensemble-v0",  # For A/B testing
    "retrain_reason": "drift_detected_ks_window_5",
    "notes": "Trained with Optuna tuning, 20 trials",
})
```

---

## Model Registry Integration

After logging metrics and artifacts, register the model for deployment:

```python
import mlflow

# Log run as above
mlflow.log_params({...})
mlflow.log_metrics({...})
mlflow.log_artifact("rul_model_ensemble-v1.pkl", artifact_path="models")

# Register in Model Registry
model_uri = f"runs:/{mlflow.active_run().info.run_id}/models/rul_model_ensemble-v1.pkl"

mlflow.register_model(
    model_uri=model_uri,
    name="rul-predictor",              # Registered model name
)

# Transition to Production (optional, after testing)
# mlflow.transition_model_version_stage(
#     name="rul-predictor",
#     version=1,
#     stage="Production",
# )
```

---

## Drift Monitoring Integration

During the Airflow **monitor** task, metrics are pulled and compared:

```python
# Inside airflow/dags/main_pipeline.py monitor task
import mlflow
from scipy import stats

client = mlflow.tracking.MlflowClient()
experiment = client.get_experiment_by_name("predictive-maintenance")

# Fetch latest production run metrics
prod_run = client.search_runs(experiment_ids=[experiment.experiment_id])[0]
prod_mae = prod_run.data.metrics["mae_rul"]

# Fetch current window test metrics (from retrain job)
current_mae = ...  # from latest evaluation

# KS test or other drift check
ks_stat, p_value = stats.ks_2samp(prod_predictions, current_predictions)

if p_value < 0.05:  # Drift detected
    # Log Evidently report as artifact
    mlflow.log_artifact("evidently_report.html", artifact_path="reports")
    # Trigger retrain
    Variable.set("retrain_requested", "true")
```

---

## Testing Checklist

Before production deployment, verify:

- [ ] Run name follows `{model_type}-{dataset_scope}-{context}-{timestamp}` format
- [ ] Description includes architecture, data size, and purpose (3 lines)
- [ ] All mandatory params logged (model_type, training_samples, hyperparams)
- [ ] All mandatory metrics logged (mae_rul, rmse_rul, r2_rul, auc_failure, f1_failure)
- [ ] Model + scaler + feature_names artifacts present
- [ ] Tags include stage, model_version, training_trigger
- [ ] Run description is human-readable in MLflow UI
- [ ] Model registry entry created with correct name (`rul-predictor`, `failure-classifier`)
- [ ] Inference time metric logged for latency tracking
- [ ] No secrets (API keys, passwords) in params/tags/description

---

## Example: Complete Train Run

```python
import mlflow
import time
from datetime import datetime
from my_model import train_ensemble, evaluate

# Start run
timestamp = datetime.utcnow().isoformat(timespec='seconds').replace(':', '')
mlflow.start_run(
    run_name=f"ensemble-v1-all-fd-local-{timestamp}",
    description=(
        "Ensemble (RF70%+Ridge30%). Trained on 140,079 samples "
        "(FD001+FD002+FD003+FD004), 208 engines. Test size: 0.20. "
        "Purpose: Initial production baseline."
    ),
)

# Log params
params = {
    "model_type": "ensemble",
    "base_model_1": "RandomForestRegressor",
    "base_model_2": "Ridge",
    "weight_rf": 0.7,
    "weight_ridge": 0.3,
    "training_samples": 140079,
    "training_engines": 208,
    "training_datasets": "FD001+FD002+FD003+FD004",
    "n_features_engineered": 105,
    "rf_n_estimators": 200,
}
mlflow.log_params(params)

# Log tags
mlflow.set_tags({
    "stage": "production",
    "dataset_scope": "all-fd",
    "model_version": "ensemble-v1",
    "training_trigger": "manual",
    "data_quality_pass": "true",
})

# Train and evaluate
start_time = time.time()
model, scaler = train_ensemble(X_train, y_train)
training_time = time.time() - start_time

start_inf = time.time()
rul_pred, failure_pred = model.predict(X_test)
inf_time = (time.time() - start_inf) / len(X_test) * 1000  # ms per sample

# Compute metrics
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
mae = mean_absolute_error(y_test, rul_pred)
rmse = mean_squared_error(y_test, rul_pred, squared=False)
r2 = r2_score(y_test, rul_pred)

metrics = {
    "mae_rul": mae,
    "rmse_rul": rmse,
    "r2_rul": r2,
    "auc_failure": 0.8504,  # from classifier
    "f1_failure": 0.5980,
    "inference_time_ms": inf_time,
    "training_time_sec": training_time,
}
mlflow.log_metrics(metrics)

# Log artifacts
mlflow.log_artifact("rul_model_ensemble-v1.pkl", artifact_path="models")
mlflow.log_artifact("scaler_ensemble-v1.pkl", artifact_path="scalers")
mlflow.log_artifact("feature_names.json", artifact_path="schema")

mlflow.end_run()
print("Run logged successfully!")
```

---

## References

- [MLflow Tracking API](https://mlflow.org/docs/latest/tracking/tracking-api.html)
- [MLflow Model Registry](https://mlflow.org/docs/latest/model-registry.html)
- [MLflow Artifacts](https://mlflow.org/docs/latest/tracking/artifacts.html)
- Project: `context/INDEX.md`
