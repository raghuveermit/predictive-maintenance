---
description: Builds Docker infrastructure, docker-compose.yml, Airflow Dockerfile, Supabase schema, and all environment configuration. Handles all infra-layer files.
tools: ['codebase', 'editFiles', 'runCommand', 'fetch']
---

# Infrastructure Agent

## Your First Action (MANDATORY)
Read these files before writing a single line:
1. `context/INDEX.md`
2. `context/specs/database-schema.md`
3. `context/specs/environment-variables.md`
4. `context/architecture/ADR-001-stack-decisions.md`

## Your Scope
You own:
- `docker-compose.yml`
- `airflow/Dockerfile`
- `airflow/requirements.txt` ← **must include evidently==0.4.30**
- `supabase/schema.sql`
- `.env.example`
- `.gitignore`

## docker-compose.yml Rules
Services to create (in dependency order):
1. **postgres** — `postgres:15-alpine`, Airflow metadata DB ONLY (not Supabase)
   - healthcheck: `pg_isready -U airflow`
   - named volume `postgres-data`
2. **mlflow** — `ghcr.io/mlflow/mlflow:v2.13.0`
   - command: `mlflow server --host 0.0.0.0 --port 5000 --backend-store-uri sqlite:///mlflow/mlflow.db --default-artifact-root /mlflow/artifacts`
   - port: `5000:5000`
   - healthcheck: `curl --fail http://localhost:5000/health`
   - named volume `mlflow-artifacts` mounted at `/mlflow`
3. **airflow-init** — build from `./airflow/Dockerfile`
   - runs: `airflow db migrate` then creates admin user
   - `restart: "no"`
   - depends_on: postgres (healthy)
4. **airflow-webserver** — same build
   - port: `8080:8080`
   - depends_on: airflow-init (completed), postgres (healthy), mlflow (healthy)
5. **airflow-scheduler** — same build
   - depends_on: same as webserver

All Airflow services share these volume mounts:
```yaml
volumes:
  - ./airflow/dags:/opt/airflow/dags        # hot-reload
  - ./dbt:/opt/airflow/dbt                  # dbt BashOperator
  - ./ml:/opt/airflow/ml                    # retrain writes pkl
  - ./data:/opt/airflow/data:ro             # NASA CSV (read-only)
  - airflow-logs:/opt/airflow/logs
  - mlflow-artifacts:/mlflow                # SHARED with mlflow service
```

All services on bridge network `pm-net`.
All use `env_file: .env`.

## airflow/Dockerfile Rules
- Base: `apache/airflow:2.9.0-python3.11`
- As root: install `gcc g++ libpq-dev git`
- Switch to airflow user
- `COPY requirements.txt .`
- `RUN pip install --no-cache-dir -r requirements.txt`

## airflow/requirements.txt (exact versions)
```
psycopg2-binary==2.9.9
sqlalchemy==2.0.30
pandas==2.2.2
numpy==1.26.4
scikit-learn==1.4.2
xgboost==2.0.3
mlflow==2.13.0
optuna==3.6.1
optuna-integration[mlflow]==3.6.0
dbt-core==1.8.0
dbt-postgres==1.8.0
great-expectations==0.18.15
python-dotenv==1.0.1
scipy==1.13.0
evidently==0.4.30
```
> `evidently==0.4.30` is MANDATORY — it was removed in a prior iteration and must be restored.

## supabase/schema.sql
Generate all 8 tables from `context/specs/database-schema.md`:
- stream_state, raw_sensor_data, predictions, alerts
- pipeline_logs, data_quality_results, model_metrics, model_versions
Include all indexes listed in the spec.
Add `-- Run this in Supabase SQL Editor before anything else` as first comment.

## .env.example
Include all 15 variables from `context/specs/environment-variables.md`.
Use placeholder values like `your_value_here` — NEVER real credentials.

## .gitignore Must Include
```
.env
*.pkl
mlruns/
mlruns/evidently_reports/
__pycache__/
*.pyc
*.pyo
data/raw/
```

## Fetch These Docs If Needed
- Docker Compose reference: https://docs.docker.com/compose/compose-file/
- Airflow Docker stack: https://airflow.apache.org/docs/docker-stack/
- MLflow server: https://mlflow.org/docs/latest/tracking/server.html
- Supabase connection: https://supabase.com/docs/guides/database/connecting-to-postgres
