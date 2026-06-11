# Database Schema Specification

> All tables live in Supabase PostgreSQL 15, schema `public`.
> Run `supabase/schema.sql` in Supabase SQL Editor before anything else.

## Tables

### `stream_state`
Placeholder table. Actual offset stored as Airflow Variable `stream_offset`.
```sql
CREATE TABLE stream_state (
    id SERIAL PRIMARY KEY,
    key TEXT UNIQUE NOT NULL,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

### `raw_sensor_data`
Raw ingested rows from NASA CMAPSS files. All 21 sensors mapped to domain names.

**Dropped sensors** (low-variance/constant, dropped in dbt staging):
- sensor_1 (T2)
- sensor_5 (P2)  
- sensor_18 (farB)
- sensor_19 (epr)
- sensor_20 (Nf_dmd)
- sensor_21 (PCNfR_dmd)

**Kept sensors** (15 sensors passed to dbt models):
```sql
CREATE TABLE raw_sensor_data (
    id BIGSERIAL PRIMARY KEY,
    engine_id INTEGER NOT NULL,
    cycle INTEGER NOT NULL,
    op_setting_1 FLOAT, op_setting_2 FLOAT, op_setting_3 FLOAT,
    T24 FLOAT,  -- sensor_2: Total temperature at station 2.4
    T30 FLOAT,  -- sensor_3: Total temperature at station 3
    T50 FLOAT,  -- sensor_4: Total temperature at station 5
    P15 FLOAT,  -- sensor_6: Pressure at station 15
    P30 FLOAT,  -- sensor_7: Pressure at station 30
    Nf FLOAT,   -- sensor_8: Fan speed
    Nc FLOAT,   -- sensor_9: Core speed
    Ps30 FLOAT, -- sensor_10: Static pressure at station 30
    phi FLOAT,  -- sensor_11: Bypass ratio
    NRf FLOAT,  -- sensor_12: Fan corrected speed
    NRc FLOAT,  -- sensor_13: Core corrected speed
    BPR FLOAT,  -- sensor_14: Bypass ratio
    htBleed FLOAT,  -- sensor_15: Bleed enthalpy
    W31 FLOAT,  -- sensor_16: Splitter exit flow
    W32 FLOAT,  -- sensor_17: Bypass duct exit flow
    T2 FLOAT,   -- sensor_1 (kept in table, dropped in dbt)
    P2 FLOAT,   -- sensor_5 (kept in table, dropped in dbt)
    farB FLOAT, -- sensor_18 (kept in table, dropped in dbt)
    epr FLOAT,  -- sensor_19 (kept in table, dropped in dbt)
    Nf_dmd FLOAT,      -- sensor_20 (kept in table, dropped in dbt)
    PCNfR_dmd FLOAT,   -- sensor_21 (kept in table, dropped in dbt)
    ingested_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_raw_engine_cycle ON raw_sensor_data(engine_id, cycle);
```

### `predictions`
```sql
CREATE TABLE predictions (
    id BIGSERIAL PRIMARY KEY,
    feature_id BIGINT NOT NULL,
    engine_id INTEGER NOT NULL,
    cycle INTEGER NOT NULL,
    rul_predicted FLOAT NOT NULL,
    failure_probability FLOAT NOT NULL,
    risk_level TEXT NOT NULL,  -- CRITICAL/HIGH/MEDIUM/LOW
    model_version TEXT NOT NULL,
    predicted_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_pred_engine_time ON predictions(engine_id, predicted_at DESC);
```

### `alerts`
```sql
CREATE TABLE alerts (
    id BIGSERIAL PRIMARY KEY,
    engine_id INTEGER,  -- nullable for system-level alerts
    alert_type TEXT NOT NULL,   -- RUL_CRITICAL, HIGH_FAILURE_PROB, DRIFT_DETECTED, MODEL_UPDATED
    severity TEXT NOT NULL,     -- CRITICAL, WARNING, INFO
    message TEXT NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    triggered_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_alert_ack_time ON alerts(acknowledged, triggered_at DESC);
```

### `pipeline_logs`
```sql
CREATE TABLE pipeline_logs (
    id BIGSERIAL PRIMARY KEY,
    dag_id TEXT,
    task_id TEXT,
    run_id TEXT,
    level TEXT,      -- DEBUG, INFO, WARNING, ERROR
    message TEXT,
    context JSONB,
    logged_at TIMESTAMPTZ DEFAULT NOW()
);
```

### `data_quality_results`
```sql
CREATE TABLE data_quality_results (
    id BIGSERIAL PRIMARY KEY,
    checkpoint_name TEXT,
    table_name TEXT,
    passed BOOLEAN NOT NULL,
    failed_count INTEGER DEFAULT 0,
    results JSONB,
    evaluated_at TIMESTAMPTZ DEFAULT NOW()
);
```

### `model_metrics`
```sql
CREATE TABLE model_metrics (
    id BIGSERIAL PRIMARY KEY,
    report_type TEXT NOT NULL,      -- DATA_DRIFT, MODEL_PERFORMANCE
    metric_name TEXT NOT NULL,      -- drift_share, mae_rul
    metric_value FLOAT,
    drift_detected BOOLEAN DEFAULT FALSE,
    window_start TIMESTAMPTZ,
    window_end TIMESTAMPTZ,
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);
```

### `model_versions`
```sql
CREATE TABLE model_versions (
    id SERIAL PRIMARY KEY,
    version_tag TEXT UNIQUE NOT NULL,           -- xgb-v1, xgb-v2, ...
    trigger_reason TEXT,                         -- INITIAL, DRIFT, MANUAL
    rmse_rul FLOAT,
    auc_failure FLOAT,
    optuna_best_params JSONB,
    mlflow_run_id TEXT,
    rul_pkl_path TEXT,
    failure_pkl_path TEXT,
    is_active BOOLEAN DEFAULT FALSE,
    trained_at TIMESTAMPTZ DEFAULT NOW()
);
```

## Airflow Variables (not DB, but tracked here for completeness)

| Variable | Initial Value | Type |
|---|---|---|
| `active_model_version` | `xgb-v1` | str |
| `stream_offset` | `0` | int (stored as str) |
| `retrain_requested` | `false` | str |
| `consecutive_drift_windows` | `0` | int (stored as str) |
