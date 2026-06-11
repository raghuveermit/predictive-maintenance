# ADR-004 — Dependency Layer Enforcement

**Status:** Accepted  
**Date:** 2025-01  

---

## The Law

All Python code in this repo must respect a strict unidirectional dependency hierarchy:

'''
Layer 0: types/constants
    ↓ (can only import stdlib + Layer 0)
Layer 1: configs
    ↓ (can import stdlib + Layers 0-1)
Layer 2: services
    ↓ (can import stdlib + third-party + Layers 0-2)
Layer 3: orchestration
    ↓ (can import anything except Layer 4)
Layer 4: UI
    (can import stdlib + third-party + Layers 0-2 only, NOT Layers 3)
'''

## Concrete File Mapping

| File | Layer | Allowed imports from project |
|---|---|---|
| `airflow/dags/utils/types.py` | 0 | None |
| `airflow/dags/utils/config.py` | 1 | Layer 0 only |
| `airflow/dags/utils/db.py` | 2 | Layers 0-1 |
| `airflow/dags/utils/logger.py` | 2 | Layers 0-1 |
| `ml/train.py` | 3 | Layers 0-2 |
| `ml/retrain.py` | 3 | Layers 0-2 |
| `airflow/dags/main_pipeline.py` | 3 | Layers 0-2 |
| `dashboard/app.py` | 4 | Layers 0-2 (NOT 3) |
| `tests/*` | N/A | Any (test isolation) |

## What `airflow/dags/utils/types.py` (Layer 0) Contains

```python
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

## What `airflow/dags/utils/config.py` (Layer 1) Contains

```python
import os
from dataclasses import dataclass
from airflow.dags.utils.types import RiskLevel  # Layer 0 — OK

@dataclass(frozen=True)
class PipelineConfig:
    db_url: str
    mlflow_tracking_uri: str
    stream_batch_size: int
    rul_alert_threshold: int
    failure_prob_threshold: float
    drift_threshold: float
    drift_n_windows: int
    max_model_versions: int
    optuna_n_trials: int

def load_config() -> PipelineConfig:
    return PipelineConfig(
        db_url=os.environ["DB_URL"],
        mlflow_tracking_uri=os.environ["MLFLOW_TRACKING_URI"],
        stream_batch_size=int(os.environ.get("STREAM_BATCH_SIZE", 200)),
        rul_alert_threshold=int(os.environ.get("RUL_ALERT_THRESHOLD", 30)),
        failure_prob_threshold=float(os.environ.get("FAILURE_PROB_THRESHOLD", 0.70)),
        drift_threshold=float(os.environ.get("DRIFT_THRESHOLD", 0.05)),
        drift_n_windows=int(os.environ.get("DRIFT_N_WINDOWS", 3)),
        max_model_versions=int(os.environ.get("MAX_MODEL_VERSIONS", 5)),
        optuna_n_trials=int(os.environ.get("OPTUNA_N_TRIALS", 30)),
    )
```

## Enforcement

### Ruff (import order + no star imports)

See `linting/ruff.toml`

### import-linter

See `linting/.importlinter` — checked in CI on every PR

### `linting/check-layers.py`

Custom AST scanner that:

1. Parses all `.py` files
2. Identifies each file's declared layer (via module path)
3. Checks all imports against the layer matrix
4. Exits with code 1 if violations found
5. Run as part of `ruff check` pre-commit hook

## CI Integration

```yaml
- name: Check dependency layers
  run: python linting/check-layers.py
```

This runs BEFORE pytest — a layer violation blocks the entire CI pipeline.
