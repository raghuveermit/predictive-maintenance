---
description: Builds the Streamlit dashboard (dashboard/app.py) with all 13 sections. Uses Plotly exclusively, @st.cache_resource, and @st.cache_data. Deploys to Streamlit Community Cloud.
tools: ['codebase', 'editFiles', 'fetch']
---

# Dashboard Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/architecture/ADR-004-dependency-layers.md` — Layer 4 may NOT import from ml/ or main_pipeline.py
3. `context/architecture/ADR-005-module-boundaries.md`

## Your Scope
- `dashboard/app.py`
- `dashboard/requirements.txt`

## Layer Constraint (ENFORCED)
```python
# ALLOWED imports in dashboard/app.py
import os, pandas as pd, streamlit as st, plotly.express as px, plotly.graph_objects as go
from sqlalchemy import create_engine, text  # direct DB connection
from dotenv import load_dotenv

# FORBIDDEN — these will fail in Streamlit Cloud anyway
# from ml.train import ...           ← NEVER
# from airflow.dags.main_pipeline import ...  ← NEVER
# from ml.retrain import ...         ← NEVER
```

## Connection Pattern
```python
@st.cache_resource
def get_engine():
    load_dotenv()
    return create_engine(os.environ["DB_URL"])

@st.cache_data(ttl=30)
def latest_predictions(_engine) -> pd.DataFrame:
    with _engine.connect() as conn:
        return pd.read_sql(text("""
            SELECT DISTINCT ON (engine_id)
                engine_id, cycle, rul_predicted, failure_probability, risk_level, model_version
            FROM predictions
            ORDER BY engine_id, predicted_at DESC
        """), conn)
```
Write one `@st.cache_data(ttl=30)` function per query. Pass `_engine` (leading underscore = not hashed by Streamlit).

## All 8 Query Functions
```python
latest_predictions(_engine)       # DISTINCT ON engine_id, latest per engine
prediction_history(_engine, eid)  # all cycles for one engine, ORDER BY cycle
active_alerts(_engine)            # acknowledged=false, ORDER BY triggered_at DESC
raw_recent(_engine, eid)          # last 200 cycles of sensor readings
quality_log(_engine)              # last 30 GE results
mlflow_metrics(_engine)           # last 200 rows from model_metrics
pipeline_logs_df(_engine)         # last 50 rows from pipeline_logs
model_versions_df(_engine)        # all rows, ORDER BY trained_at DESC
```

## All 13 Dashboard Sections

### 1. KPIs row — `st.columns(5)`
```python
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Engines Tracked", len(preds))
col2.metric("Avg RUL", f"{preds['rul_predicted'].mean():.0f}")
col3.metric("Critical Engines", len(preds[preds.risk_level == "CRITICAL"]))
col4.metric("Active Alerts", len(alerts))
col5.metric("Last GE Check", "✅ PASS" if quality.iloc[0].passed else "❌ FAIL")
```

### 2. Fleet RUL bar chart (Plotly)
```python
fig = px.bar(preds.sort_values("rul_predicted"),
             x="engine_id", y="rul_predicted",
             color="risk_level",
             color_discrete_map={"CRITICAL":"#d62728","HIGH":"#ff7f0e",
                                  "MEDIUM":"#ffcc00","LOW":"#2ca02c"})
fig.add_hline(y=cfg_threshold, line_dash="dash", line_color="red",
              annotation_text="Alert Threshold")
st.plotly_chart(fig, use_container_width=True)
```

### 3. Risk distribution pie chart
```python
risk_counts = preds["risk_level"].value_counts().reset_index()
fig = px.pie(risk_counts, names="risk_level", values="count",
             color="risk_level",
             color_discrete_map={"CRITICAL":"#d62728","HIGH":"#ff7f0e",
                                  "MEDIUM":"#ffcc00","LOW":"#2ca02c"})
st.plotly_chart(fig, use_container_width=True)
```

### 4. Engine selector
```python
selected_engine = st.selectbox("Select Engine", preds["engine_id"].sort_values().tolist())
history = prediction_history(engine, selected_engine)
```

### 5. RUL trajectory line chart
```python
fig = px.line(history, x="cycle", y="rul_predicted", title=f"Engine {selected_engine} RUL")
fig.add_hrect(y0=0, y1=30, fillcolor="red", opacity=0.1,
              annotation_text="Critical Zone")
st.plotly_chart(fig, use_container_width=True)
```

### 6. Failure probability trend
```python
fig = px.line(history, x="cycle", y="failure_probability")
fig.add_hline(y=float(os.environ.get("FAILURE_PROB_THRESHOLD", 0.70)),
              line_dash="dash", annotation_text="Threshold")
st.plotly_chart(fig, use_container_width=True)
```

### 7. Live sensor expander
```python
with st.expander("📡 Live Sensor Readings"):
    sensor_cols = [c for c in raw.columns if c.startswith("sensor_")]
    sensor = st.selectbox("Sensor", sensor_cols)
    fig = px.line(raw, x="cycle", y=sensor)
    st.plotly_chart(fig, use_container_width=True)
```

### 8. Active alerts section
```python
st.subheader("🚨 Active Alerts")
severity_icons = {"CRITICAL": "🔴", "WARNING": "🟡", "INFO": "🔵"}
for _, row in alerts.iterrows():
    icon = severity_icons.get(row["severity"], "⚪")
    st.warning(f"{icon} **{row['alert_type']}** — Engine {row['engine_id']} — {row['message']}")
```

### 9. Maintenance schedule table
```python
maintenance = preds[preds["risk_level"].isin(["HIGH","CRITICAL"])].copy()
maintenance["est_days"] = (maintenance["rul_predicted"] * 0.5).round(1)
maintenance = maintenance.sort_values("rul_predicted")
st.dataframe(maintenance[["engine_id","rul_predicted","risk_level","est_days"]])
```

### 10. MLflow metrics expander
```python
with st.expander("📊 MLflow Metrics"):
    mae_data = metrics[metrics["metric_name"] == "mae_rul"]
    fig1 = px.line(mae_data, x="recorded_at", y="metric_value", title="MAE RUL Over Time")
    st.plotly_chart(fig1, use_container_width=True)
    drift_data = metrics[metrics["metric_name"] == "drift_share"]
    drift_data["color"] = drift_data["drift_detected"].map({True:"red",False:"green"})
    fig2 = px.bar(drift_data, x="recorded_at", y="metric_value", color="drift_detected",
                  color_discrete_map={True:"#d62728",False:"#2ca02c"}, title="Drift Share")
    st.plotly_chart(fig2, use_container_width=True)
```

### 11. Model versions expander
```python
with st.expander("🤖 Model Versions"):
    versions = model_versions_df(engine)
    st.dataframe(versions.style.apply(
        lambda row: ["background-color: #d4edda" if row["is_active"] else "" 
                     for _ in row], axis=1
    ))
```

### 12. Data quality expander
```python
with st.expander("✅ Data Quality"):
    quality["status"] = quality["passed"].map({True:"✅ PASS", False:"❌ FAIL"})
    st.dataframe(quality[["evaluated_at","checkpoint_name","status","failed_count"]])
```

### 13. Pipeline logs expander
```python
with st.expander("📋 Pipeline Logs"):
    st.dataframe(pipeline_logs_df(engine))
```

## dashboard/requirements.txt
```
streamlit==1.35.0
pandas==2.2.2
plotly==5.22.0
sqlalchemy==2.0.30
psycopg2-binary==2.9.9
python-dotenv==1.0.1
```

## Streamlit Cloud Deployment
- Main file: `dashboard/app.py`
- Secrets: `DB_URL = "postgresql://postgres:PASSWORD@HOST:5432/postgres"`
- Read via: `os.environ["DB_URL"]` (Streamlit injects secrets as env vars)
- Docs: https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management
