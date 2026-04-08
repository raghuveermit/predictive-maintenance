# Context Index — Predictive Maintenance Pipeline

> This file is the **single source of truth index** for all project knowledge.
> Every agent reads this file first. Update this index whenever you add a new context document.

## Quick Reference
- **Project**: NASA CMAPSS FD001 turbofan predictive maintenance
- **Goal**: Predict Remaining Useful Life (RUL) and failure probability of engines
- **Architecture**: Airflow orchestrates a pipeline: ingest → quality → transform → train → predict → drift monitor
- **Retrain Loop**: Auto-triggered when KS drift detected across `DRIFT_N_WINDOWS` consecutive windows OR `retrain_requested` Airflow Variable set to `"true"`

---

## Architecture Decision Records (ADRs)

| ID | Title | Status | File |
|---|---|---|---|
| ADR-001 | Full Stack Selection | Accepted | `context/architecture/ADR-001-stack-decisions.md` |
| ADR-002 | Drift Detection Strategy (MLflow + scipy KS) | Accepted | `context/architecture/ADR-002-drift-detection.md` |
| ADR-003 | Evidently AI Reintegration alongside MLflow | Accepted | `context/architecture/ADR-003-evidently-reintegration.md` |
| ADR-004 | Dependency Layer Enforcement | Accepted | `context/architecture/ADR-004-dependency-layers.md` |
| ADR-005 | Module Boundary Rules | Accepted | `context/architecture/ADR-005-module-boundaries.md` |

---

## Specifications

| Topic | File |
|---|---|
| Database schema (all 8 tables + indexes) | `context/specs/database-schema.md` |
| ML pipeline (train.py + retrain.py full logic) | `context/specs/ml-pipeline-spec.md` |
| Airflow DAG (all 8 tasks, chain, branching) | `context/specs/airflow-dag-spec.md` |
| Streamlit dashboard (all 13 sections) | `context/specs/dashboard-spec.md` |
| Environment variables (all 15 vars + purpose) | `context/specs/environment-variables.md` |
| dbt models (3 models, window functions) | `context/specs/dbt-models-spec.md` |
| Evidently AI integration spec | `context/specs/evidently-integration-spec.md` |

---

## Agent Preferences & Compacted History

| File | Purpose |
|---|---|
| `context/preferences/agent-config.json` | Compacted agent preferences, style rules, last-known state |

---

## Repo Structure (canonical)

```
predictive-maintenance/
├── .github/
│   ├── copilot-instructions.md          ← Global agent rules (READ FIRST)
│   ├── copilot/                         ← All agent chatmode files
│   └── workflows/ci.yml
├── .vscode/
│   ├── settings.json                    ← Ruff, linting, editor config
│   ├── extensions.json                  ← Required extensions
│   └── mcp.json                         ← MCP server config (if used)
├── context/                             ← ALL knowledge lives here as versioned markdown
│   ├── INDEX.md                         ← THIS FILE
│   ├── architecture/                    ← ADRs
│   ├── specs/                           ← Detailed implementation specs
│   └── preferences/                     ← Agent config + compacted history
├── linting/
│   ├── ruff.toml                        ← Ruff configuration
│   ├── .importlinter                    ← Import layer enforcement
│   └── check-layers.py                  ← Layer violation scanner
├── scripts/
│   └── entropy-scan.py                  ← Background entropy management
├── airflow/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── dags/
│       ├── main_pipeline.py
│       └── utils/
│           ├── types.py                 ← Layer 0: pure data classes
│           ├── config.py                ← Layer 1: env var config
│           ├── db.py                    ← Layer 2: DB service
│           └── logger.py               ← Layer 2: logging service
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   └── models/
├── ml/
│   ├── train.py                         ← Layer 3: orchestration
│   └── retrain.py                       ← Layer 3: orchestration
├── dashboard/
│   └── app.py                           ← Layer 4: UI
├── supabase/schema.sql
├── tests/
├── data/raw/
├── mlruns/                              ← gitignored
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Key External Docs (agents may fetch these)

| Tool | URL |
|---|---|
| Airflow DAGs | https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html |
| Airflow Variables | https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/variables.html |
| dbt models | https://docs.getdbt.com/docs/build/sql-models |
| Great Expectations | https://docs.greatexpectations.io/docs/core/introduction/ |
| MLflow tracking | https://mlflow.org/docs/latest/tracking/tracking-api.html |
| MLflow model registry | https://mlflow.org/docs/latest/model-registry.html |
| Optuna MLflow integration | https://optuna-integration.readthedocs.io/en/latest/reference/generated/optuna_integration.MLflowCallback.html |
| Evidently AI | https://docs.evidentlyai.com/ |
| scipy KS test | https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ks_2samp.html |
| Streamlit secrets | https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management |

---

## Execution Order (from BUILD_INSTRUCTIONS.md)

1. Supabase project + schema.sql
2. Download NASA CMAPSS data
3. Fill `.env` completely
4. `python ml/train.py` (local venv, `MLFLOW_TRACKING_URI=./mlruns`)
5. `docker compose up -d`
6. Set 4 Airflow Variables via CLI
7. Toggle DAG on, trigger manually
8. Push to GitHub → CI runs
9. Deploy dashboard to Streamlit Cloud

---

## Versioning

| Field | Value |
|---|---|
| context_version | 1.0.0 |
| last_updated | 2025-01 |
| updated_by | orchestrator-agent |
