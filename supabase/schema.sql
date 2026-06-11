
-- // for streaming offset tracking

CREATE TABLE stream_state (
    id SERIAL PRIMARY KEY,
    key TEXT UNIQUE NOT NULL,
    value TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_stream_state_key ON stream_state(key);


-- raw_sensor_data (Raw ingested rows from NASA CMAPSS)



CREATE TABLE raw_sensor_data (
    id BIGSERIAL PRIMARY KEY,
    engine_id INTEGER NOT NULL,
    cycle INTEGER NOT NULL,
    op_setting_1 FLOAT,
    op_setting_2 FLOAT,
    op_setting_3 FLOAT,
    sensor_1 FLOAT,
    sensor_2 FLOAT,
    sensor_3 FLOAT,
    sensor_4 FLOAT,
    sensor_5 FLOAT,
    sensor_6 FLOAT,
    sensor_7 FLOAT,
    sensor_8 FLOAT,
    sensor_9 FLOAT,
    sensor_10 FLOAT,
    sensor_11 FLOAT,
    sensor_12 FLOAT,
    sensor_13 FLOAT,
    sensor_14 FLOAT,
    sensor_15 FLOAT,
    sensor_16 FLOAT,
    sensor_17 FLOAT,
    sensor_18 FLOAT,
    sensor_19 FLOAT,
    sensor_20 FLOAT,
    sensor_21 FLOAT,
    ingested_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_raw_engine_cycle ON raw_sensor_data(engine_id, cycle);
CREATE INDEX idx_raw_ingested ON raw_sensor_data(ingested_at DESC);

-- predictions (RUL and failure probability predictions)


CREATE TABLE predictions (
    id BIGSERIAL PRIMARY KEY,
    feature_id BIGINT NOT NULL,
    engine_id INTEGER NOT NULL,
    cycle INTEGER NOT NULL,
    rul_predicted FLOAT NOT NULL,
    failure_probability FLOAT NOT NULL,
    risk_level TEXT NOT NULL,
    model_version TEXT NOT NULL,
    predicted_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_pred_engine_time ON predictions(engine_id, predicted_at DESC);
CREATE INDEX idx_pred_feature_id ON predictions(feature_id);
CREATE INDEX idx_pred_risk_level ON predictions(risk_level, predicted_at DESC);

-- alerts (System and engine-level alerts)


CREATE TABLE alerts (
    id BIGSERIAL PRIMARY KEY,
    engine_id INTEGER,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    acknowledged BOOLEAN DEFAULT FALSE,
    triggered_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_alert_ack_time ON alerts(acknowledged, triggered_at DESC);
CREATE INDEX idx_alert_type ON alerts(alert_type, triggered_at DESC);
CREATE INDEX idx_alert_severity ON alerts(severity, triggered_at DESC);

-- pipeline_logs (Airflow task and pipeline logs)


CREATE TABLE pipeline_logs (
    id BIGSERIAL PRIMARY KEY,
    dag_id TEXT,
    task_id TEXT,
    run_id TEXT,
    level TEXT,
    message TEXT,
    context JSONB,
    logged_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_logs_logged_at ON pipeline_logs(logged_at DESC);
CREATE INDEX idx_logs_dag_task ON pipeline_logs(dag_id, task_id, logged_at DESC);

-- data_quality_results (Great Expectations validation results)



CREATE TABLE data_quality_results (
    id BIGSERIAL PRIMARY KEY,
    checkpoint_name TEXT,
    table_name TEXT,
    passed BOOLEAN NOT NULL,
    failed_count INTEGER DEFAULT 0,
    results JSONB,
    evaluated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_dq_checkpoint ON data_quality_results(checkpoint_name, evaluated_at DESC);
CREATE INDEX idx_dq_passed ON data_quality_results(passed, evaluated_at DESC);

-- model_metrics (Drift and performance metrics)


CREATE TABLE model_metrics (
    id BIGSERIAL PRIMARY KEY,
    report_type TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_value FLOAT,
    drift_detected BOOLEAN DEFAULT FALSE,
    window_start TIMESTAMPTZ,
    window_end TIMESTAMPTZ,
    recorded_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_metrics_report_type ON model_metrics(report_type, recorded_at DESC);
CREATE INDEX idx_metrics_drift ON model_metrics(drift_detected, recorded_at DESC);

-- model_versions (Trained model metadata)


CREATE TABLE model_versions (
    id SERIAL PRIMARY KEY,
    version_tag TEXT UNIQUE NOT NULL,
    trigger_reason TEXT,
    mae FLOAT,
    rmse FLOAT,
    r2 FLOAT,
    rul_pkl_path TEXT,
    failure_pkl_path TEXT,
    optuna_best_params JSONB,
    mlflow_run_id TEXT,
    is_active BOOLEAN DEFAULT FALSE,
    trained_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_model_version_tag ON model_versions(version_tag);
CREATE INDEX idx_model_is_active ON model_versions(is_active);
CREATE INDEX idx_model_trained_at ON model_versions(trained_at DESC);
