---
description: Builds the Airflow DAG (main_pipeline.py) with all 8 tasks. Handles task logic, branching, BashOperators for dbt, and coordinates with drift agent for monitor task.
tools: ['codebase', 'editFiles', 'fetch']
---

# Airflow DAG Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-004-dependency-layers.md`
3. `context/architecture/ADR-005-module-boundaries.md`
4. `context/architecture/ADR-002-drift-detection.md` — monitor task is complex

## Your Scope
- `airflow/dags/main_pipeline.py`
- Coordination with `drift` agent for the `monitor` task body

## DAG Definition
```python
from airflow import DAG
from airflow.operators.python import PythonOperator, BranchPythonOperator
from airflow.operators.bash import BashOperator
from airflow.operators.empty import EmptyOperator
from airflow.models import Variable
import pendulum

default_args = {
    "owner": "pm-team",
    "retries": 1,
    "retry_delay": pendulum.duration(minutes=2),
}

with DAG(
    dag_id="main_pipeline",
    schedule="*/30 * * * *",
    start_date=pendulum.datetime(2024, 1, 1, tz="UTC"),
    catchup=False,
    default_args=default_args,
) as dag:
    ...
```

## Task Chain
```
simulate_stream → quality_check → dbt_run → dbt_test → predict → monitor → check_retrain → [retrain | skip_retrain]
```

## Task: simulate_stream
```python
def _simulate_stream(**context):
    import sys; sys.path.insert(0, "/opt/airflow/dags")
    from utils.logger import get_logger
    from utils.db import get_engine
    import pandas as pd, os
    from airflow.models import Variable
    
    run_id = context["run_id"]
    log = get_logger("simulate_stream", "main_pipeline", "simulate_stream", run_id)
    
    batch_size = int(os.environ.get("STREAM_BATCH_SIZE", 200))
    dataset = os.environ.get("STREAM_DATASET", "FD001")
    offset = int(Variable.get("stream_offset", default_var="0"))
    
    df = pd.read_csv(
        f"/opt/airflow/data/raw/train_{dataset}.txt",
        sep=r"\s+", header=None,
        names=["engine_id","cycle","op_setting_1","op_setting_2","op_setting_3"] +
              [f"sensor_{i}" for i in range(1, 22)]
    )
    
    if offset + batch_size >= len(df):
        offset = 0
    
    batch = df.iloc[offset:offset + batch_size]
    batch["ingested_at"] = pd.Timestamp.utcnow()
    
    engine = get_engine()
    batch.to_sql("raw_sensor_data", engine, if_exists="append", index=False,
                 method="multi", chunksize=200)
    
    Variable.set("stream_offset", str(offset + batch_size))
    log.info(f"Ingested {len(batch)} rows, engines: {batch['engine_id'].unique().tolist()}")
```

## Task: quality_check  
- Ephemeral GE context: `gx.get_context(mode="ephemeral")`
- Pull last 1000 rows from raw_sensor_data
- Soft fail: log WARNING if expectations fail, but do NOT raise
- Insert into data_quality_results

## Tasks: dbt_run and dbt_test (BashOperator)
```python
dbt_run = BashOperator(
    task_id="dbt_run",
    bash_command="cd /opt/airflow/dbt && dbt run --profiles-dir . --project-dir . --target dev 2>&1",
    env={**os.environ, "SUPABASE_DB_HOST": os.environ["SUPABASE_DB_HOST"],
         "SUPABASE_DB_PASSWORD": os.environ["SUPABASE_DB_PASSWORD"]},
)
```
NEVER use `--full-refresh` — would destroy historical rows.

## Task: predict
1. `version = Variable.get("active_model_version")`
2. Load both pkl bundles from `/opt/airflow/ml/model_rul_{version}.pkl`
3. Query engineered_features not yet in predictions (LEFT JOIN guard), limit 2000
4. `df.reindex(columns=feat_cols, fill_value=0)`
5. Clip RUL to [0, 125]
6. Risk level:
   ```python
   def risk_level(rul: float, prob: float) -> RiskLevel:
       if rul < 15 or prob > 0.85: return "CRITICAL"
       if rul < 30 or prob > 0.70: return "HIGH"
       if rul < 60 or prob > 0.40: return "MEDIUM"
       return "LOW"
   ```
7. Write predictions to Supabase
8. Generate threshold alerts
9. Log to MLflow: count predictions, count alerts, mean RUL, mean failure_probability

## Task: monitor (SEE ALSO: drift agent)
This task has THREE parts — coordinate with the drift agent for Evidently:
- **A. scipy KS drift** (owns retrain trigger counter)
- **B. Evidently reports** (HTML reports, MLflow artifacts) — delegate to drift agent
- **C. Model performance MAE tracking**

## Task: check_retrain (BranchPythonOperator)
```python
def _check_retrain(**context) -> str:
    from airflow.models import Variable
    return "retrain" if Variable.get("retrain_requested") == "true" else "skip_retrain"

check_retrain = BranchPythonOperator(
    task_id="check_retrain",
    python_callable=_check_retrain,
)
```

## Task: retrain
```python
def _retrain(**context):
    import sys
    sys.path.insert(0, "/opt/airflow")
    from ml.retrain import main
    main()
```

## Task: skip_retrain
```python
skip_retrain = EmptyOperator(task_id="skip_retrain")
```

## Task Wiring
```python
simulate_stream_task >> quality_check_task >> dbt_run >> dbt_test >> predict_task
predict_task >> monitor_task >> check_retrain >> [retrain_task, skip_retrain]
```

## Airflow Docs
- https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html
- https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/variables.html
- https://airflow.apache.org/docs/apache-airflow/stable/core-concepts/dags.html#branching
