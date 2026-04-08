# SETUP GUIDE — How to Use These Agents

A complete, ordered walkthrough to set up VSCode Copilot agents
and build the Predictive Maintenance Pipeline on your machine.

---

## Prerequisites

Install these before starting:

```bash
# 1. VSCode (latest)
https://code.visualstudio.com/

# 2. GitHub Copilot extension + Copilot Chat
# Install from VSCode Extensions panel: "GitHub Copilot" + "GitHub Copilot Chat"

# 3. Docker Desktop
https://www.docker.com/products/docker-desktop/

# 4. Python 3.11
https://www.python.org/downloads/

# 5. Git
https://git-scm.com/

# 6. kaggle CLI (for NASA dataset)
pip install kaggle
# Set up kaggle.json credentials from kaggle.com/account
```

---

## Step 1 — Create Your Repo

```bash
# Create the project repo
mkdir predictive-maintenance && cd predictive-maintenance
git init
git checkout -b dev

# Copy the entire pm-agents/ folder INTO your repo
# The folder structure from pm-agents/ maps directly to your repo root
cp -r /path/to/pm-agents/. .

# Verify key files exist:
ls .github/copilot-instructions.md      # ← global agent rules
ls .github/copilot/                     # ← 8 agent chatmode files
ls context/INDEX.md                     # ← master knowledge index
ls context/architecture/                # ← 5 ADRs
ls linting/                             # ← ruff.toml, .importlinter, check-layers.py
ls scripts/entropy-scan.py              # ← entropy scanner
ls .vscode/settings.json                # ← VSCode config
```

---

## Step 2 — Open in VSCode

```bash
code .
```

When VSCode opens:
1. You'll see a popup: **"Install recommended extensions"** → Click **Install All**
   - This installs: GitHub Copilot, Ruff, Python, Docker, dbt Power User
2. If prompted to select a Python interpreter: choose Python 3.11

---

## Step 3 — Verify Copilot Can See Your Instructions

1. Open **Copilot Chat** panel (Ctrl+Shift+I / Cmd+Shift+I)
2. Type: `What are the architectural rules for this project?`
3. Copilot should respond with the dependency layer rules and stack from `.github/copilot-instructions.md`
4. If it doesn't: go to VSCode Settings → search "copilot instructions" → verify the file path is set

---

## Step 4 — Verify Agent Chat Modes Are Available

1. In Copilot Chat, click the **mode selector** (dropdown at the top of the chat panel)
2. You should see all 8 agents listed:
   - `orchestrator` — master coordinator
   - `infra` — Docker + schema
   - `data-layer` — dbt + Great Expectations
   - `ml` — training + retraining
   - `airflow` — DAG builder
   - `drift` — Evidently + scipy
   - `dashboard` — Streamlit UI
   - `testing` — pytest suite
   - `cicd` — GitHub Actions + linting
   - `entropy` — background cleanup

If they don't appear: File → Preferences → Settings → search `chat.modeSelector.enabled` → enable

---

## Step 5 — Install Local Python Dependencies

```bash
# Create a virtual environment
python3.11 -m venv .venv
source .venv/bin/activate          # Mac/Linux
# OR: .venv\Scripts\activate       # Windows

# Install linting tools
pip install ruff import-linter

# Install ML training dependencies (for running train.py locally)
pip install pandas==2.2.2 numpy==1.26.4 scikit-learn==1.4.2 xgboost==2.0.3 \
            mlflow==2.13.0 optuna==3.6.1 "optuna-integration[mlflow]==3.6.0" \
            sqlalchemy==2.0.30 psycopg2-binary==2.9.9 python-dotenv==1.0.1 \
            scipy==1.13.0 evidently==0.4.30

# Verify ruff works
ruff check --version
```

---

## Step 6 — Build Phase 1: Infrastructure (use `infra` agent)

In Copilot Chat, switch to **`infra` mode** and type:

```
Build docker-compose.yml, airflow/Dockerfile, airflow/requirements.txt,
supabase/schema.sql, .env.example, and .gitignore for this project.
Read context/INDEX.md and context/specs/database-schema.md first.
Remember: evidently==0.4.30 MUST be in requirements.txt.
```

Wait for it to generate all files. Then verify:
```bash
cat airflow/requirements.txt | grep evidently   # should show evidently==0.4.30
cat docker-compose.yml | grep pm-net            # should show the bridge network
```

---

## Step 7 — Build Phase 2: Data Layer (use `data-layer` agent)

Switch to **`data-layer` mode**:

```
Build all dbt models: dbt_project.yml, profiles.yml, sources.yml,
stg_raw_sensor_data.sql, cleaned_sensor_data.sql, engineered_features.sql,
and both schema.yml files. Use the specs in context/specs/dbt-models-spec.md.
```

Verify:
```bash
# Test dbt parse (no DB needed)
pip install dbt-core==1.8.0 dbt-postgres==1.8.0
cd dbt
SUPABASE_DB_HOST=localhost SUPABASE_DB_PASSWORD=dummy \
  dbt parse --profiles-dir . --project-dir .
# Should say: "Found X models, X sources..." with no errors
```

---

## Step 8 — Build Phase 3: Utilities + ML (use `ml` agent)

Switch to **`ml` mode**:

```
Build in this exact order:
1. airflow/dags/utils/types.py (Layer 0)
2. airflow/dags/utils/config.py (Layer 1)
3. airflow/dags/utils/db.py (Layer 2)
4. airflow/dags/utils/logger.py (Layer 2)
5. ml/train.py (Layer 3)
6. ml/retrain.py (Layer 3)

Read ADR-004 and ADR-005 before writing any imports.
```

After each file, run:
```bash
python linting/check-layers.py    # must show 0 violations
```

---

## Step 9 — Build Phase 4: Airflow DAG (use `airflow` + `drift` agents)

First, switch to **`airflow` mode**:
```
Build airflow/dags/main_pipeline.py with all 8 tasks.
Leave the monitor task body as a stub — the drift agent will fill it.
```

Then switch to **`drift` mode**:
```
Implement the full _monitor() function body in airflow/dags/main_pipeline.py.
Include both scipy KS detection AND Evidently AI DataDriftPreset + RegressionPreset.
Read context/specs/evidently-integration-spec.md and ADR-003 first.
```

---

## Step 10 — Build Phase 5: Dashboard (use `dashboard` agent)

Switch to **`dashboard` mode**:
```
Build dashboard/app.py with all 13 sections and dashboard/requirements.txt.
Use Plotly exclusively. Respect Layer 4 constraints — no imports from ml/ or main_pipeline.py.
```

---

## Step 11 — Build Phase 6: Tests (use `testing` agent)

Switch to **`testing` mode**:
```
Build all 4 test files: test_dbt_models.py, test_predict.py, test_retrain.py, test_quality.py.
All tests must be CI-safe: no DB connections, no Docker, no real pkl files.
```

Run tests locally:
```bash
pytest tests/ -v
# All should pass
```

---

## Step 12 — Build Phase 7: CI/CD (use `cicd` agent)

Switch to **`cicd` mode**:
```
Build .github/workflows/ci.yml with three parallel jobs: test, dbt-parse, docker-build.
The test job must include: ruff check, python linting/check-layers.py, lint-imports, pytest.
```

---

## Step 13 — Run Full Lint Check

```bash
# Layer check
python linting/check-layers.py

# Ruff lint
ruff check airflow/ ml/ dashboard/ tests/ --config linting/ruff.toml

# Import contracts (if import-linter installed)
lint-imports --config linting/.importlinter

# Entropy scan
python scripts/entropy-scan.py
```

All should be green before proceeding.

---

## Step 14 — Infrastructure Setup

### 14a. Supabase
1. Go to https://supabase.com → Create free project
2. Settings → Database → URI → copy **Direct connection** (port 5432, NOT 6543)
3. SQL Editor → paste contents of `supabase/schema.sql` → Run

### 14b. Fill .env
```bash
cp .env.example .env
# Edit .env with your real values:
# DB_URL = postgresql://postgres:PASSWORD@HOST:5432/postgres
# SUPABASE_DB_HOST = db.xxxx.supabase.co
# SUPABASE_DB_PASSWORD = your_password
# AIRFLOW__CORE__FERNET_KEY = $(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
# AIRFLOW__WEBSERVER__SECRET_KEY = $(openssl rand -hex 32)
# MLFLOW_TRACKING_URI = ./mlruns    ← for local train.py run
```

### 14c. Download NASA Data
```bash
mkdir -p data/raw
kaggle datasets download -d behrad3d/nasa-cmaps -p data/raw --unzip
ls data/raw/train_FD001.txt   # verify it exists
```

---

## Step 15 — Initial Model Training (local)

```bash
# Make sure .env has MLFLOW_TRACKING_URI=./mlruns
source .venv/bin/activate
python ml/train.py

# Should produce:
ls ml/model_rul_v1.pkl       # ✓
ls ml/model_failure_v1.pkl   # ✓
ls mlruns/                   # ✓ MLflow artifacts
```

---

## Step 16 — Start Docker Stack

```bash
# Update .env: MLFLOW_TRACKING_URI=http://mlflow:5000

docker compose up -d

# Wait for airflow-init to finish:
docker compose logs -f airflow-init
# (wait until you see "Admin user created" and it exits)

# Verify all services healthy:
curl http://localhost:5000/health      # MLflow
curl http://localhost:8080/health      # Airflow
```

---

## Step 17 — Set Airflow Variables

```bash
docker exec -it $(docker compose ps -q airflow-scheduler) bash

# Inside container:
airflow variables set active_model_version xgb-v1
airflow variables set stream_offset 0
airflow variables set retrain_requested false
airflow variables set consecutive_drift_windows 0
exit
```

---

## Step 18 — First Pipeline Run

1. Open http://localhost:8080 (admin/admin)
2. Find `main_pipeline` → toggle **ON**
3. Click **Trigger DAG** (play button)
4. Watch all 8 tasks go green
5. Check http://localhost:5000 → MLflow UI shows runs
6. Check Supabase → Table Editor → `predictions` has rows

---

## Step 19 — Push to GitHub

```bash
git add .
git commit -m "feat: initial predictive maintenance pipeline"
git remote add origin https://github.com/YOUR_USERNAME/predictive-maintenance.git
git push -u origin dev
```

GitHub Actions CI will run automatically. Check the **Actions** tab — all 3 jobs should pass.

---

## Step 20 — Deploy Streamlit Dashboard

1. Go to https://share.streamlit.io → New app
2. Repository: your repo, Branch: `dev`, Main file: `dashboard/app.py`
3. Advanced → Secrets:
   ```toml
   DB_URL = "postgresql://postgres:PASSWORD@HOST:5432/postgres"
   ```
4. Deploy → get your public URL

---

## Using the Entropy Agent (ongoing maintenance)

Run the entropy scanner anytime you want a health check:
```bash
python scripts/entropy-scan.py
```

Or use the **`entropy` Copilot agent**:
```
Run a full entropy scan. Check for stale docs, naming drifts,
dead code, and verify evidently==0.4.30 is still in requirements.
```

---

## Triggering the Retrain Loop (Demo)

```bash
# Auto trigger via dataset drift:
# Edit .env: STREAM_DATASET=FD002
docker compose restart airflow-scheduler airflow-webserver
# Run DAG 3 times → drift detected → retrain auto-triggers

# Manual trigger:
docker exec -it $(docker compose ps -q airflow-scheduler) \
  airflow variables set retrain_requested true
# Then trigger DAG via UI
```

---

## Reset Demo

```bash
# Via Airflow CLI:
docker exec -it $(docker compose ps -q airflow-scheduler) bash
airflow variables set stream_offset 0
airflow variables set retrain_requested false
airflow variables set consecutive_drift_windows 0
airflow variables set active_model_version xgb-v1
```

```sql
-- In Supabase SQL Editor:
TRUNCATE raw_sensor_data, predictions, alerts, pipeline_logs,
         data_quality_results, model_metrics RESTART IDENTITY CASCADE;
DELETE FROM model_versions WHERE version_tag != 'xgb-v1';
UPDATE model_versions SET is_active = TRUE WHERE version_tag = 'xgb-v1';
```
