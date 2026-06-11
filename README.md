# Predictive Maintenance Pipeline

A production-ready data pipeline for **Remaining Useful Life (RUL) prediction** on NASA CMAPSS turbofan engines using Apache Airflow, dbt, scikit-learn ensemble models, and MLflow.

**Stack:** Airflow 3.2.1 | PostgreSQL 15 | dbt 1.8 | scikit-learn 1.4 | MLflow 2.13 | Streamlit 1.35

---

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+
- Git

### Setup (2 minutes)

```bash
# 1. Clone and navigate
git clone https://github.com/raghuveermit/predictive-maintenance.git
cd predictive-maintenance

# 2. Start services
docker-compose up -d

# 3. Access UIs
# Airflow:   http://localhost:8080  (airflow / airflow)
# MLflow:    http://localhost:5000
# Postgres:  localhost:5432
```

### Trigger Pipeline

```bash
# Via Airflow UI: Navigate to DAGs > main_pipeline > Trigger DAG
# Or via CLI:
docker-compose exec airflow-webserver airflow dags trigger main_pipeline
```

---

## Architecture

**Pipeline Tasks (Airflow DAG):**
1. **Ingest** — CSV → PostgreSQL (Great Expectations validation)
2. **Transform** — dbt feature engineering (105 features from 21 sensors)
3. **Train** — Ensemble model: RandomForest (70%) + Ridge (30%)
4. **Predict** — RUL + failure probability on test set
5. **Evaluate** — Model metrics (R², AUC, MAE)
6. **Monitor** — KS drift detection
7. **Retrain** (Conditional) — Auto-triggered on drift

**Data:**
- NASA CMAPSS datasets (FD001-FD004)
- 160,359 training samples from 707 engines
- 15 sensors, 21 operating conditions

**Model Performance:**
- R² (RUL): **0.684**
- AUC (Failure): **0.850**
- Inference time: **12.3ms**

---

## Project Structure

```
predictive-maintenance/
├── airflow/                    # Orchestration (Airflow DAGs)
│   ├── dags/main_pipeline.py  # Main 8-task pipeline
│   ├── requirements.txt        # Airflow dependencies
│   └── Dockerfile
├── ml/                         # Model training & inference
│   ├── train.py               # Ensemble training
│   ├── retrain.py             # Auto-retraining on drift
│   ├── features.py            # 105-feature engineering
│   └── model.py               # Inference pipeline
├── dbt/                        # Data transformation
│   ├── models/
│   │   ├── staging/           # Raw data cleaning
│   │   └── marts/             # Aggregated features
│   └── dbt_project.yml
├── dashboard/                  # Streamlit visualization
│   └── app.py                 # Live predictions UI
├── data/raw/                   # NASA CMAPSS datasets (FD001-FD004)
├── other/context/              # Architecture & specifications
│   ├── INDEX.md               # Single source of truth
│   ├── architecture/          # ADRs (Architecture Decision Records)
│   └── specs/                 # Full pipeline specs
├── docker-compose.yml         # Multi-container setup
├── supabase/schema.sql        # Database schema (8 tables)
└── .env                       # Environment variables (local only)
```

---

## Configuration

### Environment Variables

Copy `.env.example` to `.env` and configure:

```env
# Database (Supabase PostgreSQL or local)
DB_URL=postgresql://...

# Airflow
AIRFLOW__DATABASE__SQL_ALCHEMY_CONN=postgresql+psycopg2://airflow:airflow@postgres:5432/airflow
AIRFLOW__CORE__FERNET_KEY=<your-key>
AIRFLOW__API__SECRET_KEY=<your-key>

# MLflow
MLFLOW_TRACKING_URI=http://mlflow:5000

# Pipeline parameters
RUL_ALERT_THRESHOLD=30
FAILURE_PROB_THRESHOLD=0.70
DRIFT_THRESHOLD=0.05
DRIFT_N_WINDOWS=3
```

See `other/context/specs/environment-variables.md` for all 15 variables.

---

## Usage

### View Predictions

```bash
# Dashboard
streamlit run dashboard/app.py
# Opens: http://localhost:8501
```

### Access MLflow Models

```
http://localhost:5000
# View all runs, metrics, artifacts, and compare models
```

### Monitor Logs

```bash
# Airflow logs
tail -f airflow/logs/dag_id=main_pipeline/*/

# Container logs
docker-compose logs -f airflow-scheduler
```

### Run Tests

```bash
pytest tests/ -v --cov
ruff check . --line-length=100
```

---

## Documentation

| File | Purpose |
|------|---------|
| [other/context/INDEX.md](other/context/INDEX.md) | Architecture overview & quick reference |
| [other/context/architecture/ADR-001-stack-decisions.md](other/context/architecture/ADR-001-stack-decisions.md) | Stack decisions rationale |
| [other/context/specs/airflow-dag-spec.md](other/context/specs/airflow-dag-spec.md) | Full DAG task details |
| [other/context/specs/ml-pipeline-spec.md](other/context/specs/ml-pipeline-spec.md) | Model training logic |
| [other/context/specs/database-schema.md](other/context/specs/database-schema.md) | 8-table schema design |

---

## Troubleshooting

### Airflow redirects to `airflow-webserver:8080`
Fix in `.env`: Set `AIRFLOW__API__BASE_URL=http://localhost:8080`

### MLflow models not appearing
Check container health: `docker-compose ps`
Verify: `curl http://localhost:5000`

### PostgreSQL connection errors
Ensure `pm-postgres` is healthy: `docker-compose logs postgres`

### Docker build issues
Clean rebuild: `docker-compose down && docker-compose build --no-cache && docker-compose up`

---

## Contributing

1. Create a feature branch: `git checkout -b feature/your-feature`
2. Make changes and test locally
3. Commit: `git commit -m "feat: description"`
4. Push: `git push origin feature/your-feature`
5. Create a Pull Request

---

## License

MIT License — see LICENSE file

---

## Support

- **Issues**: Create a GitHub Issue
- **Docs**: See `other/context/` for comprehensive specs
- **Questions**: Check existing issues or discussions
