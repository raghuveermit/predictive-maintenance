# Predictive Maintenance Pipeline — Global Copilot Instructions

## Project Identity
This is a **Predictive Maintenance Pipeline** for NASA CMAPSS turbofan engine data.
Full spec lives in `context/INDEX.md`. Every agent MUST read that file before acting.

## Stack (canonical — do not deviate)
| Layer | Tool | Version |
|---|---|---|
| Orchestration | Apache Airflow | 2.9 |
| Database | Supabase PostgreSQL | 15 |
| Data Quality | Great Expectations | 0.18 |
| Transformation | dbt Core + dbt-postgres | 1.8 |
| ML | XGBoost + scikit-learn | 2.0 / 1.4 |
| Experiment Tracking | MLflow | 2.13 |
| Drift Monitoring | MLflow + scipy + **Evidently AI** | 2.13 / 1.13 / 0.4.x |
| Hyperparameter Tuning | Optuna | 3.6 |
| Dashboard | Streamlit | 1.35 |
| CI/CD | GitHub Actions | — |
| Testing | pytest | — |

> Evidently AI was removed in a prior iteration and is now RE-ADDED alongside MLflow.
> Both must coexist: MLflow tracks metrics/params; Evidently generates drift/regression HTML reports.

## Mandatory Architectural Law — Dependency Layers
Code MUST respect this strict import hierarchy. Violations are lint errors (checked by `linting/check-layers.py` and enforced in CI):

```
types/constants  ──▶  configs  ──▶  services  ──▶  orchestration  ──▶  UI
```

Concretely mapped to this repo:
```
airflow/dags/utils/types.py      (layer 0 — pure data classes, no imports from project)
airflow/dags/utils/config.py     (layer 1 — reads env vars, imports only layer 0)
airflow/dags/utils/db.py         (layer 2 — service, imports layers 0-1)
airflow/dags/utils/logger.py     (layer 2 — service, imports layers 0-1)
ml/train.py / ml/retrain.py      (layer 3 — orchestration, imports layers 0-2)
airflow/dags/main_pipeline.py    (layer 3 — orchestration, imports layers 0-2)
dashboard/app.py                 (layer 4 — UI, may import layers 0-2 only)
```

**Never import a higher layer from a lower layer.**
**Never import `main_pipeline` or `app.py` from service code.**

## Module Boundary Rules
- `ml/` must NOT import from `airflow/`
- `dashboard/` must NOT import from `ml/` or `airflow/`  
- `airflow/dags/utils/` must NOT import from `dbt/`
- Tests in `tests/` may import from any layer but never modify global state

## Code Quality Rules (ruff enforced)
- Line length: 100
- Python 3.11 target
- No `print()` — use `get_logger()` from `airflow/dags/utils/logger.py`
- No bare `except:` — always catch specific exceptions
- No `import *`
- All functions must have type annotations
- Docstrings required on all public functions and classes

## Context Engineering Protocol
- ALL design decisions must be documented as ADRs in `context/architecture/`
- ALL specs live in `context/specs/` as versioned markdown
- Agent chat history MUST be compacted into `context/preferences/agent-config.json`
- Before answering ANY architectural question, read `context/INDEX.md`
- If you create a new design decision, add it to `context/INDEX.md` immediately

## Evidently AI Integration (MANDATORY)
Evidently AI must be added to:
1. `airflow/requirements.txt`: `evidently==0.4.30`
2. `airflow/dags/main_pipeline.py` monitor task: generate `DataDriftPreset` and `RegressionPreset` HTML reports
3. Reports saved to `mlruns/evidently_reports/` and logged as MLflow artifacts
4. `context/architecture/ADR-003-evidently-ai-reintegration.md` documents why

## File Naming Conventions
- Python: `snake_case.py`
- SQL: `snake_case.sql`
- Markdown docs: `UPPER-CASE.md` for top-level, `kebab-case.md` for nested
- Config files: `kebab-case.toml` / `kebab-case.json`

## Git Hygiene
- Never commit: `.env`, `*.pkl`, `mlruns/`, `__pycache__/`, `*.pyc`
- Commit prefix required: `feat:`, `fix:`, `chore:`, `docs:`, `refactor:`
- Branch strategy: `main` (protected) ← PRs from `dev` only
