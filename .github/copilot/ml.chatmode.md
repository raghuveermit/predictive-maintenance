---
description: Builds the ML layer — utils (types/config/db/logger), ml/train.py, and ml/retrain.py. Owns MLflow + Optuna integration and model versioning.
tools: ['codebase', 'editFiles', 'fetch']
---

# ML Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-004-dependency-layers.md` — build layers in order
3. `context/architecture/ADR-005-module-boundaries.md` — ml/ cannot import from airflow dag
4. `context/preferences/agent-config.json` — compacted decisions

## Your Scope (build in this order)
1. `airflow/dags/utils/types.py` — Layer 0
2. `airflow/dags/utils/config.py` — Layer 1
3. `airflow/dags/utils/db.py` — Layer 2
4. `airflow/dags/utils/logger.py` — Layer 2
5. `ml/train.py` — Layer 3
6. `ml/retrain.py` — Layer 3

## Layer 0: types.py
```python
"""Layer 0 — Pure type definitions. NO project imports allowed."""
from dataclasses import dataclass
from typing import Literal

RiskLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
AlertType = Literal["RUL_CRITICAL", "HIGH_FAILURE_PROB", "DRIFT_DETECTED", "MODEL_UPDATED"]
Severity = Literal["CRITICAL", "WARNING", "INFO"]

@dataclass
class PredictionRecord:
    engine_id: int
    cycle: int
    rul_predicted: float
    failure_probability: float
    risk_level: RiskLevel
    model_version: str

@dataclass
class DriftResult:
    feature: str
    ks_statistic: float
    p_value: float
    is_drifted: bool
```

## Layer 1: config.py
- Single `PipelineConfig` frozen dataclass
- Single `load_config() -> PipelineConfig` function reading from `os.environ`
- All 15 env vars from `context/specs/environment-variables.md`
- ONLY imports: stdlib (`os`, `dataclasses`), Layer 0 types

## Layer 2: db.py
```python
"""Layer 2 — Database service. Imports: stdlib, sqlalchemy, Layer 0-1."""
import os
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

_engine: Engine | None = None

def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            os.environ["DB_URL"],
            pool_pre_ping=True,
            pool_size=5
        )
    return _engine

def run(sql: str, params: dict | None = None) -> None:
    with get_engine().connect() as conn:
        conn.execute(text(sql), params or {})
        conn.commit()
```

## Layer 2: logger.py
```python
"""Layer 2 — Logging service. Custom SupabaseHandler logs to pipeline_logs table."""
import logging
from airflow.dags.utils.db import run  # Layer 2 → Layer 2: OK (same level)

class SupabaseHandler(logging.Handler):
    def __init__(self, dag_id: str, task_id: str, run_id: str) -> None: ...
    def emit(self, record: logging.LogRecord) -> None:
        try:
            run(
                "INSERT INTO pipeline_logs (dag_id, task_id, run_id, level, message) "
                "VALUES (:dag_id, :task_id, :run_id, :level, :message)",
                {"dag_id": self.dag_id, ...}
            )
        except Exception:
            pass  # logging must never crash the pipeline

def get_logger(name: str, dag_id: str, task_id: str, run_id: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.addHandler(logging.StreamHandler())
    logger.addHandler(SupabaseHandler(dag_id, task_id, run_id))
    return logger
```

## ml/train.py — Key Rules
1. Load `data/raw/train_FD001.txt` — 26 cols, space-delimited, no header
2. Column names: `engine_id, cycle, op_setting_1-3, sensor_1-21`
3. Drop sensors 1, 5, 6, 10, 16, 18, 19 (same as dbt)
4. RUL = `min(max_cycle_per_engine - cycle, 125)`
5. Binary label = `rul <= 30`
6. Feature engineering: mirror dbt SQL exactly using pandas groupby+transform
7. Split 80/20 by engine_id — NOT random row split (prevents leakage)
8. Optuna study for both regressor and classifier:
   ```python
   study = optuna.create_study(direction="minimize", study_name="rul_baseline")
   mlflow_callback = MLflowCallback(tracking_uri=os.environ["MLFLOW_TRACKING_URI"],
                                     metric_name="val_mae")
   study.optimize(objective, n_trials=n_trials, callbacks=[mlflow_callback])
   ```
9. MLflow parent run: `mlflow.start_run(run_name="xgb-v1-baseline")`
10. pkl bundle: `{"model": model, "scaler": scaler, "features": feature_cols}`
11. Insert into `model_versions` with `version_tag="xgb-v1"`, `trigger_reason="INITIAL"`, `is_active=True`

Optuna search space:
- `n_estimators`: suggest_int(100, 500)
- `max_depth`: suggest_int(3, 8)
- `learning_rate`: suggest_float(0.01, 0.2, log=True)
- `subsample`: suggest_float(0.6, 1.0)
- `colsample_bytree`: suggest_float(0.6, 1.0)

XGBoost kwargs: always include `tree_method="hist"`, `eval_metric="mae"` (regressor), `eval_metric="auc"` (classifier)

Docs: https://optuna.readthedocs.io/en/stable/tutorial/10_key_features/001_first.html
Docs: https://mlflow.org/docs/latest/tracking/tracking-api.html
Docs: https://xgboost.readthedocs.io/en/stable/treemethod.html

## ml/retrain.py — Key Rules
1. Query `model_versions` for max version number → increment (e.g. `xgb-v3`)
2. Load ALL rows from `engineered_features` (joined with rul) as training data
3. Same Optuna study structure as train.py
4. `mlflow.MlflowClient()` for model registry transitions to "Staging" then "Production"
5. If new models beat baseline: transition to "Production", demote previous
6. Prune if `len(model_versions) > MAX_MODEL_VERSIONS`:
   ```python
   rows = query_model_versions_ordered_by_trained_at_asc()
   to_delete = rows[:len(rows) - MAX_MODEL_VERSIONS]
   for row in to_delete:
       os.remove(f"ml/{row.rul_pkl_path}")
       os.remove(f"ml/{row.failure_pkl_path}")
       delete_from_model_versions(row.id)
   ```
7. Set all `is_active = False`, then new row `is_active = True`
8. `airflow.models.Variable.set("active_model_version", new_version_tag)` — requires Airflow installed
9. Insert MODEL_UPDATED alert (severity=INFO)
10. Reset: `retrain_requested="false"`, `consecutive_drift_windows="0"`

Docs: https://mlflow.org/docs/latest/model-registry.html
Docs: https://optuna-integration.readthedocs.io/en/latest/reference/generated/optuna_integration.MLflowCallback.html

## Validation Rule
After writing any file, run:
```
python linting/check-layers.py
```
Zero violations required before committing.
