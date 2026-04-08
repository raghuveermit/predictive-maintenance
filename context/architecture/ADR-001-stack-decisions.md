# ADR-001 — Full Stack Selection

**Status:** Accepted  
**Date:** 2025-01  
**Deciders:** Project team  

---

## Context

We need a production-quality predictive maintenance pipeline for NASA CMAPSS FD001 turbofan sensor data. The pipeline must ingest streaming data, transform it, run ML inference, detect model drift, retrain automatically, and surface results in a dashboard — all on free-tier infrastructure.

## Decision

| Layer | Choice | Rejected Alternatives | Reason |
|---|---|---|---|
| Orchestration | **Airflow 2.9** (Docker) | Prefect, Dagster, cron | Industry standard, rich operators, Variables API for state |
| Database | **Supabase PostgreSQL 15** | SQLite, MongoDB, local PG | Free tier, managed, PostgREST API, direct port-5432 connection |
| Data Quality | **Great Expectations 0.18** | Pandera, deequ | Ephemeral context avoids filesystem writes; rich expectation suite |
| Transformation | **dbt Core 1.8** | Pandas ETL, SQLMesh | SQL-native, testable, lineage graph, Jinja env_var for secrets |
| ML Framework | **XGBoost 2.0 + sklearn 1.4** | LightGBM, PyTorch | Best documented for tabular, native hist tree method, pkl portability |
| Experiment Tracking | **MLflow 2.13** | W&B, Neptune | Self-hosted, free, Model Registry, works with Optuna integration |
| Drift Monitoring | **MLflow + scipy + Evidently AI** | Whylogs, NannyML | scipy KS for real-time counters; Evidently for HTML reports + visual |
| Hyperparameter Tuning | **Optuna 3.6** | Hyperopt, Ray Tune | Native MLflow integration via `MLflowCallback`, easy Airflow invocation |
| Dashboard | **Streamlit 1.35** | Grafana, Dash, Metabase | Free Community Cloud deploy, Python-native, `@st.cache_resource` |
| CI/CD | **GitHub Actions** | CircleCI, Jenkins | Free tier, native GitHub, parallel jobs |

## Consequences

- All services run in Docker on the same `pm-net` bridge network
- `mlflow` service and `airflow` services share a named volume for artifacts
- Supabase requires direct connection (port 5432), NOT pooler (port 6543)
- dbt and SQLAlchemy both mandate direct connections
- Streamlit deployed separately on Community Cloud (not Docker)
