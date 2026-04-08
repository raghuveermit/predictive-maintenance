# SETUP GUIDE — Predictive Maintenance Pipeline Agents

This guide walks you through every step: installing the agents, setting up VS Code,
running each agent in sequence, and executing the full build on your system.

---

## PART 1 — Copy the Agent Scaffold Into Your Repo

Your repo structure will be: `predictive-maintenance/`

```bash
# 1. Create your project repo
mkdir predictive-maintenance && cd predictive-maintenance
git init
git checkout -b dev

# 2. Copy everything from the pm-agents/ scaffold into your repo root
#    (The scaffold contains .github/, .vscode/, context/, linting/, scripts/)
cp -r /path/to/pm-agents/. .

# 3. Create all the empty source directories the agents will fill
mkdir -p airflow/dags/utils airflow/dags
mkdir -p dbt/models/staging dbt/models/marts
mkdir -p ml dashboard supabase tests data/raw
touch airflow/__init__.py airflow/dags/__init__.py airflow/dags/utils/__init__.py
touch ml/__init__.py dashboard/__init__.py

# 4. Initial commit
git add .
git commit -m "chore: initialize agent scaffold"
git push -u origin dev   # after creating GitHub repo
```

---

## PART 2 — Install VS Code Extensions

Open VS Code in the repo root:
```bash
code .
```

VS Code will prompt: **"Do you want to install the recommended extensions?"** → Click **Install All**

If it doesn't prompt, open the Extensions panel (`Ctrl+Shift+X`) and search for:
- `GitHub Copilot` — main LLM engine
- `GitHub Copilot Chat` — the chat panel where agents run
- `Ruff` (charliermarsh.ruff) — Python linter/formatter
- `Python` (ms-python.python)
- `dbt Power User` (innoverio) — dbt model previews

---

## PART 3 — Enable GitHub Copilot Chat Modes

The `.github/copilot/` directory contains 10 `.chatmode.md` files. These are **custom chat modes** that turn each file into a specialist agent.

### How to activate an agent in VS Code:
1. Open the **Copilot Chat panel** (`Ctrl+Shift+I` or click the Copilot icon in the sidebar)
2. Click the **chat mode dropdown** at the top of the chat panel (it shows "Ask" by default)
3. Select any of the custom agents — they appear automatically because they're in `.github/copilot/`

### Available agents:
| Agent File | Purpose | When to Use |
|---|---|---|
| `orchestrator.chatmode.md` | Sequences the entire build | START HERE |
| `infra.chatmode.md` | Docker, Dockerfile, schema | Phase 1 |
| `data-layer.chatmode.md` | dbt models + GE quality | Phase 2 |
| `ml.chatmode.md` | utils/ + train.py + retrain.py | Phase 3 |
| `airflow.chatmode.md` | main_pipeline.py DAG | Phase 4 |
| `drift.chatmode.md` | monitor task + Evidently | Phase 5 |
| `dashboard.chatmode.md` | Streamlit app (all 13 sections) | Phase 6 |
| `testing.chatmode.md` | All 4 test files | Phase 7 |
| `cicd.chatmode.md` | GitHub Actions CI | Phase 8 |
| `entropy.chatmode.md` | Codebase cleanup | Ongoing |

> **Tip**: The global rules in `.github/copilot-instructions.md` apply to ALL agents and to
> regular Copilot Chat. VS Code Copilot reads this file automatically.

---

## PART 4 — Set Up Python Environment

```bash
# In the repo root
python3.11 -m venv .venv
source .venv/bin/activate      # Mac/Linux
# .venv\Scripts\activate       # Windows

# Install tools needed to run checks locally
pip install ruff import-linter pytest pytest-cov \
    pandas numpy scikit-learn xgboost mlflow optuna \
    great-expectations==0.18.15 scipy sqlalchemy \
    psycopg2-binary python-dotenv evidently==0.4.30 \
    dbt-core==1.8.0 dbt-postgres==1.8.0

# Verify layer checker works (will show 0 violations on empty repo)
python linting/check-layers.py
```

---

## PART 5 — Run the Agents (Full Build Sequence)

### Step 5.1 — Start with the Orchestrator

Open Copilot Chat → switch to **orchestrator** mode → type:
```
Start the full build. Follow the Phase 1–10 sequence in your instructions.
```
The orchestrator will tell you which agent to switch to next. Follow it.

---

### Step 5.2 — Infrastructure (switch to `infra` mode)
```
Generate docker-compose.yml, airflow/Dockerfile, airflow/requirements.txt,
supabase/schema.sql, .env.example, and .gitignore.
Make sure evidently==0.4.30 is in requirements.txt.
```
**What to verify after:**
```bash
# Schema file exists
cat supabase/schema.sql | grep "CREATE TABLE" | wc -l
# Should show 8

# Evidently is present
grep "evidently" airflow/requirements.txt
# Should show: evidently==0.4.30
```

---

### Step 5.3 — Data Layer (switch to `data-layer` mode)
```
Generate dbt_project.yml, profiles.yml, sources.yml,
stg_raw_sensor_data.sql, cleaned_sensor_data.sql, engineered_features.sql,
and both schema.yml files.
```
**Verify:**
```bash
cd dbt
# Parse dbt (validates SQL without DB connection)
SUPABASE_DB_HOST=localhost SUPABASE_DB_PASSWORD=dummy \
  dbt parse --profiles-dir . --profile predictive_maintenance
cd ..
```

---

### Step 5.4 — Utils + ML Layer (switch to `ml` mode)
```
Build in order:
1. airflow/dags/utils/types.py (Layer 0)
2. airflow/dags/utils/config.py (Layer 1)
3. airflow/dags/utils/db.py (Layer 2)
4. airflow/dags/utils/logger.py (Layer 2)
5. ml/train.py
6. ml/retrain.py
```
**Verify after each file:**
```bash
python linting/check-layers.py
# Must show 0 violations after each file
```

---

### Step 5.5 — Airflow DAG (switch to `airflow` mode)
```
Build airflow/dags/main_pipeline.py with all 8 tasks.
Leave the monitor task body empty for now — that's the drift agent's job.
```

---

### Step 5.6 — Drift Monitoring (switch to `drift` mode)
```
Implement the full monitor task body in main_pipeline.py.
Include: scipy KS drift detection, Evidently DataDriftPreset + RegressionPreset reports,
MAE computation, MLflow logging, and drift window counter.
```
**Verify Evidently integration:**
```bash
python -c "from evidently.report import Report; from evidently.metric_preset import DataDriftPreset; print('OK')"
```

---

### Step 5.7 — Dashboard (switch to `dashboard` mode)
```
Build dashboard/app.py with all 13 sections.
Use only Plotly charts, @st.cache_data(ttl=30), and @st.cache_resource for engine.
```

---

### Step 5.8 — Tests (switch to `testing` mode)
```
Build tests/test_dbt_models.py, test_predict.py, test_retrain.py, test_quality.py.
All tests must be CI-safe (no live DB connection).
```
**Verify:**
```bash
pytest tests/ -v
# All tests must pass
```

---

### Step 5.9 — CI/CD (switch to `cicd` mode)
```
Verify .github/workflows/ci.yml is complete with 3 jobs:
test (ruff + layer-check + import-linter + pytest), dbt-parse, docker-build.
```

---

### Step 5.10 — Full Lint Check
```bash
# All of these must pass with 0 errors:
ruff check airflow/ ml/ dashboard/ tests/ --config linting/ruff.toml
python linting/check-layers.py
lint-imports --config linting/.importlinter
```

---

## PART 6 — Run the Project

### Step 6.1 — Supabase Setup
1. Create free project at https://supabase.com
2. Go to **Settings → Database → URI** → copy the **Direct connection** (port **5432**)
3. Go to **SQL Editor** → paste and run `supabase/schema.sql`
4. Copy host and password for `.env`

### Step 6.2 — Fill .env
```bash
cp .env.example .env
# Edit .env with your actual values:
# DB_URL = postgresql://postgres:PASSWORD@HOST:5432/postgres
# SUPABASE_DB_HOST = db.xxxx.supabase.co
# SUPABASE_DB_PASSWORD = your_password
# AIRFLOW__CORE__FERNET_KEY = (generate below)
# AIRFLOW__WEBSERVER__SECRET_KEY = (generate below)

# Generate keys:
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
openssl rand -hex 32
```

### Step 6.3 — Download NASA Data
```bash
pip install kaggle
kaggle datasets download -d behrad3d/nasa-cmaps -p data/raw --unzip
ls data/raw/train_FD001.txt   # verify it exists
```

### Step 6.4 — Initial Model Training (local, before Docker)
```bash
# Set local MLflow URI for pre-Docker run
export MLFLOW_TRACKING_URI=./mlruns

python ml/train.py
# Produces: ml/model_rul_v1.pkl, ml/model_failure_v1.pkl
# Inserts xgb-v1 row into Supabase model_versions
# Creates ./mlruns/ directory with experiment data
```

### Step 6.5 — Start Docker Stack
```bash
docker compose up -d

# Monitor startup
docker compose logs -f airflow-init
# Wait until you see: "airflow-init exited with code 0"

# Verify services healthy
curl http://localhost:5000/health    # MLflow
curl http://localhost:8080/health    # Airflow
```

### Step 6.6 — Configure Airflow Variables
```bash
# Run inside the scheduler container
docker exec -it $(docker compose ps -q airflow-scheduler) bash -c "
  airflow variables set active_model_version xgb-v1
  airflow variables set stream_offset 0
  airflow variables set retrain_requested false
  airflow variables set consecutive_drift_windows 0
"
```

### Step 6.7 — Trigger the Pipeline
1. Open http://localhost:8080 (login: admin / admin)
2. Find `main_pipeline` in the DAG list
3. Toggle it **ON**
4. Click **▶ Trigger DAG**
5. Watch all 8 tasks turn green
6. Check Supabase tables are populated
7. Open http://localhost:5000 to see MLflow runs

### Step 6.8 — Push to GitHub
```bash
# Make sure these are gitignored
cat .gitignore | grep -E "pkl|mlruns|\.env"

git add .
git commit -m "feat: initial predictive maintenance pipeline"
git push origin dev
# Create PR: dev → main in GitHub UI
# CI will run automatically — all 3 jobs must pass
```

### Step 6.9 — Deploy Dashboard
1. Go to https://share.streamlit.io
2. Click **New app**
3. Connect your GitHub repo → select `dashboard/app.py`
4. Click **Advanced settings → Secrets** and add:
   ```toml
   DB_URL = "postgresql://postgres:PASSWORD@HOST:5432/postgres"
   ```
5. Click **Deploy**

---

## PART 7 — Ongoing Entropy Management

```bash
# Run entropy scanner anytime you feel the codebase is getting messy
python scripts/entropy-scan.py --fix-report
cat entropy-report.md

# Switch to @entropy agent in Copilot Chat to fix issues:
# "Read entropy-report.md and fix all HIGH severity issues"
```

---

## PART 8 — Triggering the Retrain Demo

```bash
# Force drift by switching to a different dataset
# Edit .env: STREAM_DATASET=FD002
docker compose restart airflow-scheduler airflow-webserver

# Trigger DAG 3 times manually (or wait for scheduled runs)
# After 3 drifted windows: retrain_requested → true → retrain task fires
# Watch in MLflow UI: http://localhost:5000
```

---

## Quick Reference: Agent → File Mapping

| Agent | Files It Builds |
|---|---|
| `infra` | `docker-compose.yml`, `airflow/Dockerfile`, `airflow/requirements.txt`, `supabase/schema.sql`, `.env.example` |
| `data-layer` | `dbt/**/*.sql`, `dbt/**/*.yml` |
| `ml` | `airflow/dags/utils/*.py` (layers 0-2), `ml/train.py`, `ml/retrain.py` |
| `airflow` | `airflow/dags/main_pipeline.py` |
| `drift` | monitor task body (inside `main_pipeline.py`) |
| `dashboard` | `dashboard/app.py`, `dashboard/requirements.txt` |
| `testing` | `tests/*.py` |
| `cicd` | `.github/workflows/ci.yml` |
| `entropy` | Fixes stale code/docs across all files |
| `orchestrator` | Sequences all agents, maintains `context/INDEX.md` |
