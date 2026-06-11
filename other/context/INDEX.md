# Context Index — Predictive Maintenance Pipeline

> This file is the **single source of truth index** for all project knowledge.
> Every agent reads this file first. Update this index whenever you add a new context document.

## Quick Reference

- **Project**: NASA CMAPSS FD001-FD004 turbofan predictive maintenance
- **Goal**: Predict Remaining Useful Life (RUL [0,1]) and failure probability across multi-regime operating conditions
- **Data**: 160,359 samples from 707 engines across 4 NASA datasets
- **Architecture**: Airflow orchestrates: ingest → quality → transform → train ensemble → predict → drift monitor
- **ML Model**: RandomForest (70%) + Ridge (30%) voting ensemble (R²=0.684, AUC=0.850)
- **Retrain Loop**: Auto-triggered when KS drift detected across `DRIFT_N_WINDOWS` consecutive windows OR `retrain_requested` Airflow Variable set to `"true"`

---

## Stack (Canonical — Enforced in CI)

| Layer | Tool | Version | Purpose |
|---|---|---|---|
| **Orchestration** | Apache Airflow | 3.2.1 | DAG scheduling, task dependencies |
| **Database** | Supabase PostgreSQL | 15 | All 8 tables: raw_sensor_data, predictions, alerts, etc. |
| **Data Quality** | Great Expectations | 0.18 | Validation checkpoints during ingestion |
| **Transformation** | dbt Core + dbt-postgres | 1.8 | 105-feature engineering, mart aggregations |
| **ML (Regressor)** | scikit-learn RandomForest + Ridge | 1.4 | RUL prediction ensemble |
| **ML (Classifier)** | scikit-learn RandomForest | 1.4 | Failure probability (binary) |
| **Experiment Tracking** | MLflow | 2.13 | Model runs, metrics, artifacts, descriptions |
| **Drift Monitoring** | MLflow + scipy KS test | 2.13 / 1.13 | KS test triggers retraining |
| **Drift Reports** | Evidently AI | 0.4.30 | HTML reports (DataDriftPreset, RegressionPreset) |
| **Dashboard** | Streamlit | 1.35 | Predictions UI + live engine tracking |
| **CI/CD** | GitHub Actions | — | ruff lint, pytest, layer-check, docker-build |
| **Testing** | pytest | — | Data integrity, model I/O, schema validation |

---

## Architecture Decision Records (ADRs)

| ID | Title | Status | File |
|---|---|---|---|
| ADR-001 | Full Stack Selection | Accepted | `context/architecture/ADR-001-stack-decisions.md` |
| ADR-002 | Drift Detection Strategy (MLflow + scipy KS) | Accepted | `context/architecture/ADR-002-drift-detection.md` |
| ADR-003 | Evidently AI Reintegration alongside MLflow | Accepted | `context/architecture/ADR-003-evidently-reintegration.md` |
| ADR-004 | Dependency Layer Enforcement | Accepted | `context/architecture/ADR-004-dependency-layers.md` |
| ADR-005 | Module Boundary Rules | Accepted | `context/architecture/ADR-005-module-boundaries.md` |
| ADR-006 | Ensemble Learning (RF + Ridge) | Accepted | `context/architecture/ADR-006-ensemble-learning.md` |
| ADR-007 | Multi-Dataset Training (FD001-FD004) | Accepted | `context/architecture/ADR-007-multi-dataset-training.md` |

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
| MLflow Logging Convention | `context/specs/mlflow-logging-convention.md` |

---

## Agent Preferences & Compacted History

| File | Purpose |
|---|---|
| `context/preferences/agent-config.json` | Compacted agent preferences, style rules, last-known state |

---

## Model Versioning Convention

**All models follow kebab-case naming**:
```
ensemble-v1     (RandomForest+Ridge, 160K multi-dataset)
ensemble-v2     (Future: with stacking layer)
lstm-v1         (Future: LSTM sequence model)
```

**MLflow Logging** (required for each model run):

1. **Run Name**: `{model_name}-{dataset_scope}-{timestamp}`
   - Example: `ensemble-v1-all-fd-2026-04-10T01:57`
   
2. **Description** (1-2 liner, visible in MLflow UI):
   - Example: `Ensemble (RF70%+Ridge30%) trained on 160K samples (FD001-FD004). R²=0.684, AUC=0.850.`
   
3. **Params**:
   ```python
   mlflow.log_params({
       "model_type": "ensemble",
       "base_model_1": "RandomForestRegressor",
       "base_model_2": "Ridge",
       "weight_rf": 0.7,
       "weight_ridge": 0.3,
       "training_samples": 140079,
       "training_engines": 208,
       "datasets": "FD001+FD002+FD003+FD004",
   })
   ```

4. **Metrics** (test set):
   ```python
   mlflow.log_metrics({
       "mae_rul": 0.1307,
       "rmse_rul": 0.1623,
       "r2_rul": 0.6839,
       "auc_failure": 0.8504,
       "f1_failure": 0.5980,
       "inference_time_ms": 12.3,
   })
   ```

5. **Artifacts**:
   - `rul_model_ensemble-v1.pkl` — RUL regressor ensemble bundle
   - `failure_model_ensemble-v1.pkl` — Failure classifier bundle
   - `scaler_ensemble-v1.pkl` — StandardScaler (fitted on train set)
   - `feature_names.json` — 105 engineered feature names

---

## Key Implementation Notes

### Data Transformations

1. **CSV → Engineered** (ml/data.py)
   - Drop 7 low-variance sensors: `[1, 5, 6, 10, 16, 18, 19]`
   - Keep 15 sensors: `[2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21]`
   - Generate 105 features: polynomial, rolling stats, ratios
   - Normalize per-engine: `RUL = time_in_cycles / max_time_per_engine`
   - Scale globally: StandardScaler on train set

2. **dbt Transformation** (dbt/models/)
   - `stg_raw_sensor_data.sql` — dedup, clean nulls
   - `engineered_features.sql` — window functions, rolling means
   - `cleaned_sensor_data.sql` — final mart

3. **MLflow Logging** (ml/model.py)
   - Log all hyperparameters
   - Log test metrics (MAE, R², AUC, F1)
   - Include human-readable description
   - Save ensemble bundle as artifact

### Schema Validation

All tables in [context/specs/database-schema.md](context/specs/database-schema.md):

- `raw_sensor_data` — 26 columns (engine_id, cycle, 21 sensors + 4 op settings)
- `engineered_features` — 105 + engine_id + cycle
- `predictions` — engine_id, cycle, rul_predicted, failure_probability, risk_level
- `model_versions` — version_tag, mae, rmse, r2, is_active, trained_at
- Plus 4 other tables: alerts, pipeline_logs, data_quality_results, model_metrics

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
| Airflow DAGs | <https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html> |
| Airflow Docker Compose | <https://airflow.apache.org/docs/apache-airflow/stable/howto/docker-compose/index.html> |
| Airflow Variables | <https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/variables.html> |
| dbt models | <https://docs.getdbt.com/docs/build/sql-models> |
| Great Expectations | <https://docs.greatexpectations.io/docs/core/introduction/> |
| MLflow tracking | <https://mlflow.org/docs/latest/tracking/tracking-api.html> |
| MLflow model registry | <https://mlflow.org/docs/latest/model-registry.html> |
| Optuna MLflow integration | <https://optuna-integration.readthedocs.io/en/latest/reference/generated/optuna_integration.MLflowCallback.html> |
| Evidently AI | <https://docs.evidentlyai.com/> |
| scipy KS test | <https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ks_2samp.html> |
| Streamlit secrets | <https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management> |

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
