# Environment Variables Specification

> Source of truth for all `.env` variables. Copy `.env.example` → `.env` and fill all values.

## Database

| Variable | Example | Source | Used by |
|---|---|---|---|
| `DB_URL` | `postgresql://postgres:PASSWORD@HOST:5432/postgres` | Supabase Settings → Database → URI (port 5432, NOT 6543) | SQLAlchemy, all tasks |
| `SUPABASE_DB_HOST` | `db.xxxx.supabase.co` | Extracted from DB_URL | dbt profiles.yml |
| `SUPABASE_DB_USER` | `postgres` | Always `postgres` | dbt profiles.yml |
| `SUPABASE_DB_PASSWORD` | `your_password` | Extracted from DB_URL | dbt profiles.yml |
| `SUPABASE_DB_NAME` | `postgres` | Always `postgres` | dbt profiles.yml |

## Airflow

| Variable | Value | Notes |
|---|---|---|
| `AIRFLOW__CORE__EXECUTOR` | `LocalExecutor` | Single-node, no Celery |
| `AIRFLOW__CORE__LOAD_EXAMPLES` | `false` | Clean UI |
| `AIRFLOW__DATABASE__SQL_ALCHEMY_CONN` | `postgresql+psycopg2://airflow:airflow@postgres:5432/airflow` | LOCAL postgres container, NOT Supabase |
| `AIRFLOW__CORE__FERNET_KEY` | 44-char base64 | Generate: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `AIRFLOW__WEBSERVER__SECRET_KEY` | 64-char hex | Generate: `openssl rand -hex 32` |

## MLflow

| Variable | Value | Notes |
|---|---|---|
| `MLFLOW_TRACKING_URI` | `http://localhost:5000` | In Docker: service name resolves. Locally for train.py: `./mlruns` |

## Pipeline Thresholds

| Variable | Default | Type | Purpose |
|---|---|---|---|
| `STREAM_BATCH_SIZE` | `200` | int | Rows ingested per DAG run |
| `STREAM_DATASET` | `FD001` | str | NASA CMAPSS dataset file prefix (FD001–FD004) |
| `RUL_ALERT_THRESHOLD` | `30` | int | Cycles below which RUL_CRITICAL alert fires |
| `FAILURE_PROB_THRESHOLD` | `0.70` | float | Probability above which HIGH_FAILURE_PROB alert fires |
| `DRIFT_THRESHOLD` | `0.05` | float | KS test p-value threshold (p < 0.05 = drifted column) |
| `DRIFT_N_WINDOWS` | `3` | int | Consecutive drifted windows before auto-retrain |
| `MAX_MODEL_VERSIONS` | `5` | int | Oldest pkl pruned when total exceeds this |
| `OPTUNA_N_TRIALS` | `30` | int | Optuna trials per retrain study |

## Notes

- **Never commit `.env`** — it is in `.gitignore`
- Use `.env.example` with placeholder values for documentation
- All vars loaded via `python-dotenv` at startup: `from dotenv import load_dotenv; load_dotenv()`
- In Docker, vars are injected via `docker-compose.yml` `env_file: .env`
- For initial `ml/train.py` run (before Docker): set `MLFLOW_TRACKING_URI=./mlruns` in terminal or `.env`
