# ADR-005 — Module Boundary Rules

**Status:** Accepted  
**Date:** 2025-01  

---

## Boundary Matrix

The repo is divided into 5 top-level modules. Cross-module imports are forbidden unless explicitly listed below.

| Module | May import from | May NOT import from |
|---|---|---|
| `airflow/` | `airflow/dags/utils/` (internal), stdlib, third-party | `ml/`, `dashboard/`, `dbt/` |
| `ml/` | `airflow/dags/utils/` (types, config, db), stdlib, third-party | `airflow/dags/main_pipeline.py`, `dashboard/` |
| `dashboard/` | `airflow/dags/utils/` (db, config), stdlib, third-party | `ml/`, `airflow/dags/main_pipeline.py` |
| `dbt/` | SQL only — no Python imports | N/A |
| `tests/` | Any module (read-only, no state mutation) | N/A |

## Rationale

- `ml/train.py` and `ml/retrain.py` are invoked from within Airflow containers via `sys.path.insert` — they must be self-contained
- `dashboard/app.py` runs on Streamlit Cloud — it cannot import Docker-internal modules
- `dbt/` is pure SQL — Python should never patch dbt internals

## Enforcement

### `linting/.importlinter` contracts
```ini
[importlinter:contract:ml-isolation]
name = ml must not import airflow dag
type = forbidden
source_modules = ml
forbidden_modules = airflow.dags.main_pipeline

[importlinter:contract:dashboard-isolation]
name = dashboard must not import ml or orchestration
type = forbidden
source_modules = dashboard
forbidden_modules =
    ml.train
    ml.retrain
    airflow.dags.main_pipeline
```

### Module boundary violations caught by
1. `lint-imports` CLI tool (runs `linting/.importlinter`)
2. `linting/check-layers.py` AST scan
3. GitHub Actions CI (`test` job, runs before docker-build)

## What To Do When a Boundary Is Needed

If you genuinely need to share logic across modules:
1. Extract the shared logic into `airflow/dags/utils/` (Layer 0, 1, or 2)
2. Document the extraction as a new ADR or ADR amendment
3. Verify both modules can import from `utils/` without circular deps
4. Update `context/INDEX.md`
