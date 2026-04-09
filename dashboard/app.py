"""Predictive Maintenance Dashboard — Streamlit Cloud Edition.

Layer 4 UI (dashboard-only imports allowed):
- sqlalchemy, pandas, streamlit, plotly
- airflow/dags/utils/types.py, config.py, db.py, logger.py
- NO imports from ml/ or airflow/dags/main_pipeline.py

Features:
- 13 dashboard sections with Plotly charts
- Direct Supabase connection via SQLAlchemy
- Caching: @st.cache_resource for engine, @st.cache_data(ttl=30) for queries
- Real-time metrics and alerts
"""

from datetime import datetime
import os

from dotenv import load_dotenv
import pandas as pd
import plotly.express as px
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
import streamlit as st

# ============================================================================
# Configuration & Constants
# ============================================================================

load_dotenv()

RISK_COLORS = {
    "CRITICAL": "#d62728",
    "HIGH": "#ff7f0e",
    "MEDIUM": "#ffcc00",
    "LOW": "#2ca02c",
}

SEVERITY_ICONS = {
    "CRITICAL": "🔴",
    "WARNING": "🟡",
    "INFO": "🔵",
}

RUL_ALERT_THRESHOLD = int(os.environ.get("RUL_ALERT_THRESHOLD", "30"))
FAILURE_PROB_THRESHOLD = float(os.environ.get("FAILURE_PROB_THRESHOLD", "0.70"))

st.set_page_config(
    page_title="Predictive Maintenance Dashboard",
    page_icon="🚀",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ============================================================================
# Caching Layer
# ============================================================================


@st.cache_resource
def get_engine() -> Engine:
    """Cached SQLAlchemy engine for Supabase connection.

    Returns:
        SQLAlchemy Engine instance.
    """
    db_url = os.environ.get("DB_URL")
    if not db_url:
        st.error("Missing DB_URL environment variable")
        st.stop()

    return create_engine(
        db_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
    )


@st.cache_data(ttl=30)
def latest_predictions(_engine: Engine) -> pd.DataFrame:
    """Latest predictions, one per engine (DISTINCT ON).

    Args:
        _engine: SQLAlchemy engine (leading underscore = not hashed).

    Returns:
        DataFrame with engine_id, cycle, rul_predicted, failure_probability,
        risk_level, model_version, predicted_at.
    """
    with _engine.connect() as conn:
        query = text(
            """
            SELECT DISTINCT ON (engine_id)
                engine_id, cycle, rul_predicted, failure_probability,
                risk_level, model_version, predicted_at
            FROM predictions
            ORDER BY engine_id, predicted_at DESC
        """
        )
        return pd.read_sql(query, conn)


@st.cache_data(ttl=30)
def prediction_history(_engine: Engine, engine_id: int) -> pd.DataFrame:
    """Full prediction history for one engine.

    Args:
        _engine: SQLAlchemy engine.
        engine_id: Engine ID.

    Returns:
        DataFrame with all predictions for engine, ordered by cycle.
    """
    with _engine.connect() as conn:
        query = text(
            """
            SELECT cycle, rul_predicted, failure_probability, risk_level,
                   model_version, predicted_at
            FROM predictions
            WHERE engine_id = :engine_id
            ORDER BY cycle ASC
        """
        )
        return pd.read_sql(query, conn, params={"engine_id": engine_id})


@st.cache_data(ttl=30)
def active_alerts(_engine: Engine) -> pd.DataFrame:
    """Active (unacknowledged) alerts.

    Args:
        _engine: SQLAlchemy engine.

    Returns:
        DataFrame with engine_id, alert_type, severity, message, triggered_at.
    """
    with _engine.connect() as conn:
        query = text(
            """
            SELECT engine_id, alert_type, severity, message, triggered_at,
                   acknowledged, id
            FROM alerts
            WHERE acknowledged = false
            ORDER BY triggered_at DESC
            LIMIT 100
        """
        )
        return pd.read_sql(query, conn)


@st.cache_data(ttl=30)
def raw_recent(_engine: Engine, engine_id: int, limit: int = 200) -> pd.DataFrame:
    """Recent raw sensor readings for one engine.

    Args:
        _engine: SQLAlchemy engine.
        engine_id: Engine ID.
        limit: Number of recent rows.

    Returns:
        DataFrame with raw sensor data.
    """
    with _engine.connect() as conn:
        query = text(
            f"""
            SELECT cycle, op_setting_1, op_setting_2, op_setting_3,
                   {", ".join([f"sensor_{i}" for i in range(1, 22)])}
            FROM raw_sensor_data
            WHERE engine_id = :engine_id
            ORDER BY cycle DESC
            LIMIT {limit}
            """
        )
        df = pd.read_sql(query, conn, params={"engine_id": engine_id})
        return df.sort_values("cycle")


@st.cache_data(ttl=30)
def quality_log(_engine: Engine, limit: int = 30) -> pd.DataFrame:
    """Data quality check results.

    Args:
        _engine: SQLAlchemy engine.
        limit: Number of recent checks.

    Returns:
        DataFrame with check_name, passed, details, checked_at.
    """
    with _engine.connect() as conn:
        query = text(
            f"""
            SELECT check_name, passed, details, checked_at
            FROM data_quality_results
            ORDER BY checked_at DESC
            LIMIT {limit}
        """
        )
        return pd.read_sql(query, conn)


@st.cache_data(ttl=30)
def mlflow_metrics(_engine: Engine, limit: int = 200) -> pd.DataFrame:
    """MLflow logged metrics (drift, MAE, etc).

    Args:
        _engine: SQLAlchemy engine.
        limit: Number of recent records.

    Returns:
        DataFrame with metric_name, metric_value, drift_detected, recorded_at.
    """
    with _engine.connect() as conn:
        query = text(
            f"""
            SELECT metric_name, metric_value, drift_detected,
                   report_type, recorded_at
            FROM model_metrics
            ORDER BY recorded_at DESC
            LIMIT {limit}
        """
        )
        return pd.read_sql(query, conn)


@st.cache_data(ttl=30)
def pipeline_logs(_engine: Engine, limit: int = 50) -> pd.DataFrame:
    """Pipeline task logs.

    Args:
        _engine: SQLAlchemy engine.
        limit: Number of recent logs.

    Returns:
        DataFrame with dag_id, task_id, level, message, recorded_at.
    """
    with _engine.connect() as conn:
        query = text(
            f"""
            SELECT dag_id, task_id, level, message, recorded_at
            FROM pipeline_logs
            ORDER BY recorded_at DESC
            LIMIT {limit}
        """
        )
        return pd.read_sql(query, conn)


@st.cache_data(ttl=30)
def model_versions(_engine: Engine) -> pd.DataFrame:
    """All trained model versions.

    Args:
        _engine: SQLAlchemy engine.

    Returns:
        DataFrame with version_tag, mae, rmse, r2, is_active, trained_at.
    """
    with _engine.connect() as conn:
        query = text(
            """
            SELECT version_tag, mae, rmse, r2, is_active, trigger_reason,
                   trained_at
            FROM model_versions
            ORDER BY trained_at DESC
        """
        )
        return pd.read_sql(query, conn)


# ============================================================================
# Main Dashboard
# ============================================================================


def main() -> None:
    """Main dashboard layout with 13 sections."""
    st.title("🚀 Predictive Maintenance Dashboard")
    st.markdown("**Real-time RUL predictions, drift monitoring, and alerts**")

    engine = get_engine()

    # ========================================================================
    # Section 1: KPIs Row (5 metrics)
    # ========================================================================
    st.subheader("📊 Fleet Overview")

    preds = latest_predictions(engine)

    if len(preds) == 0:
        st.warning("No predictions available yet. Check pipeline status.")
        return

    col1, col2, col3, col4, col5 = st.columns(5)

    with col1:
        st.metric("Engines Tracked", len(preds))

    with col2:
        avg_rul = preds["rul_predicted"].mean()
        st.metric("Avg RUL", f"{avg_rul:.0f} cycles")

    with col3:
        critical_count = len(preds[preds["risk_level"] == "CRITICAL"])
        st.metric("Critical Engines", critical_count)

    with col4:
        alerts_df = active_alerts(engine)
        st.metric("Active Alerts", len(alerts_df))

    with col5:
        quality_df = quality_log(engine, limit=1)
        if len(quality_df) > 0:
            passed = quality_df.iloc[0]["passed"]
            st.metric(
                "Last QC",
                "✅ PASS" if passed else "❌ FAIL",
            )
        else:
            st.metric("Last QC", "—")

    st.divider()

    # ========================================================================
    # Section 2: Fleet RUL Bar Chart
    # ========================================================================
    st.subheader("📈 Fleet RUL Distribution")

    preds_sorted = preds.sort_values("rul_predicted")
    fig_bar = px.bar(
        preds_sorted,
        x="engine_id",
        y="rul_predicted",
        color="risk_level",
        color_discrete_map=RISK_COLORS,
        title="RUL by Engine",
        labels={"engine_id": "Engine ID", "rul_predicted": "RUL (cycles)"},
    )
    fig_bar.add_hline(
        y=RUL_ALERT_THRESHOLD,
        line_dash="dash",
        line_color="red",
        annotation_text=f"Alert Threshold ({RUL_ALERT_THRESHOLD})",
    )
    st.plotly_chart(fig_bar, use_container_width=True)

    # ========================================================================
    # Section 3: Risk Distribution Pie Chart
    # ========================================================================
    st.subheader("🎯 Risk Level Distribution")

    risk_counts = preds["risk_level"].value_counts().reset_index()
    risk_counts.columns = ["risk_level", "count"]
    fig_pie = px.pie(
        risk_counts,
        names="risk_level",
        values="count",
        color="risk_level",
        color_discrete_map=RISK_COLORS,
        title="Engines by Risk Level",
    )
    st.plotly_chart(fig_pie, use_container_width=True)

    st.divider()

    # ========================================================================
    # Section 4: Engine Selector
    # ========================================================================
    st.subheader("🔍 Engine Deep Dive")

    selected_engine = st.selectbox(
        "Select Engine",
        preds["engine_id"].sort_values().unique().tolist(),
        key="engine_selector",
    )

    history = prediction_history(engine, selected_engine)

    if len(history) == 0:
        st.warning(f"No prediction history for engine {selected_engine}")
        st.stop()

    # ========================================================================
    # Section 5: RUL Trajectory Line Chart
    # ========================================================================
    st.subheader(f"📉 Engine {selected_engine} RUL Trajectory")

    fig_rul = px.line(
        history,
        x="cycle",
        y="rul_predicted",
        title=f"Engine {selected_engine} RUL Over Time",
        markers=True,
        labels={"cycle": "Cycle", "rul_predicted": "RUL (cycles)"},
    )
    fig_rul.add_hrect(
        y0=0,
        y1=RUL_ALERT_THRESHOLD,
        fillcolor="red",
        opacity=0.1,
        annotation_text="Critical Zone",
    )
    st.plotly_chart(fig_rul, use_container_width=True)

    col_rul, col_fail = st.columns(2)

    # ========================================================================
    # Section 6: Failure Probability Trend
    # ========================================================================
    with col_fail:
        st.subheader("⚠️ Failure Probability Trend")

        fig_prob = px.line(
            history,
            x="cycle",
            y="failure_probability",
            title="Failure Probability Over Time",
            markers=True,
        )
        fig_prob.add_hline(
            y=FAILURE_PROB_THRESHOLD,
            line_dash="dash",
            line_color="orange",
            annotation_text=f"Threshold ({FAILURE_PROB_THRESHOLD:.0%})",
        )
        st.plotly_chart(fig_prob, use_container_width=True)

    # ========================================================================
    # Section 7: Live Sensor Expander
    # ========================================================================
    with col_rul, st.expander("📡 Live Sensor Readings", expanded=False):
        raw = raw_recent(engine, selected_engine, limit=200)

        if len(raw) > 0:
            sensor_cols = [c for c in raw.columns if c.startswith("sensor_")]
            selected_sensor = st.selectbox(
                "Select Sensor",
                sensor_cols,
                key="sensor_select",
            )

            fig_sensor = px.line(
                raw,
                x="cycle",
                y=selected_sensor,
                title=f"{selected_sensor} Over Time",
                markers=True,
            )
            st.plotly_chart(fig_sensor, use_container_width=True)
        else:
            st.info("No raw sensor data available yet")

    st.divider()

    # ========================================================================
    # Section 8: Active Alerts Section
    # ========================================================================
    st.subheader("🚨 Active Alerts")

    alerts_df = active_alerts(engine)

    if len(alerts_df) > 0:
        for _, alert_row in alerts_df.iterrows():
            icon = SEVERITY_ICONS.get(alert_row["severity"], "⚪")
            with st.container(border=True):
                col_icon, col_msg = st.columns([0.5, 9.5])
                with col_icon:
                    st.write(icon)
                with col_msg:
                    st.write(
                        f"**{alert_row['alert_type']}** — "
                        f"Engine {alert_row['engine_id']} — "
                        f"{alert_row['message']}"
                    )
                    st.caption(f"Triggered: {alert_row['triggered_at']}")
    else:
        st.success("✅ No active alerts")

    st.divider()

    # ========================================================================
    # Section 9: Maintenance Schedule Table
    # ========================================================================
    st.subheader("🔧 Maintenance Schedule")

    maintenance = preds[preds["risk_level"].isin(["HIGH", "CRITICAL"])].copy()
    maintenance["est_days"] = (maintenance["rul_predicted"] * 0.5).round(1)
    maintenance = maintenance.sort_values("rul_predicted")

    if len(maintenance) > 0:
        st.dataframe(
            maintenance[["engine_id", "rul_predicted", "risk_level", "est_days"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No engines in HIGH/CRITICAL status — maintenance not required")

    st.divider()

    # ========================================================================
    # Section 10: MLflow Metrics Expander
    # ========================================================================
    with st.expander("📊 MLflow Metrics", expanded=False):
        metrics_df = mlflow_metrics(engine, limit=200)

        if len(metrics_df) > 0:
            # MAE time series
            mae_data = metrics_df[metrics_df["metric_name"] == "mae_rul"]
            if len(mae_data) > 0:
                fig_mae = px.line(
                    mae_data.sort_values("recorded_at"),
                    x="recorded_at",
                    y="metric_value",
                    title="MAE RUL Over Time",
                    markers=True,
                )
                st.plotly_chart(fig_mae, use_container_width=True)

            # Drift share time series
            drift_data = metrics_df[metrics_df["metric_name"] == "drift_share_ks"]
            if len(drift_data) > 0:
                fig_drift = px.bar(
                    drift_data.sort_values("recorded_at"),
                    x="recorded_at",
                    y="metric_value",
                    color="drift_detected",
                    color_discrete_map={True: "#d62728", False: "#2ca02c"},
                    title="Drift Share Over Time",
                )
                st.plotly_chart(fig_drift, use_container_width=True)
        else:
            st.info("No metrics logged yet")

    # ========================================================================
    # Section 11: Model Versions Expander
    # ========================================================================
    with st.expander("🤖 Model Versions", expanded=False):
        versions_df = model_versions(engine)

        if len(versions_df) > 0:
            versions_display = versions_df[
                [
                    "version_tag",
                    "mae",
                    "rmse",
                    "r2",
                    "is_active",
                    "trained_at",
                ]
            ].copy()

            def highlight_active(row):
                """Highlight active model version row."""
                if row["is_active"]:
                    return ["background-color: #d4edda"] * len(row)
                return [""] * len(row)

            st.dataframe(
                versions_display.style.apply(highlight_active, axis=1),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No trained models yet")

    # ========================================================================
    # Section 12: Data Quality Expander
    # ========================================================================
    with st.expander("✅ Data Quality", expanded=False):
        quality_df = quality_log(engine, limit=30)

        if len(quality_df) > 0:
            quality_display = quality_df[
                [
                    "check_name",
                    "passed",
                    "details",
                    "checked_at",
                ]
            ].copy()
            quality_display["status"] = quality_display["passed"].map(
                {True: "✅ PASS", False: "❌ FAIL"}
            )

            st.dataframe(
                quality_display[["check_name", "status", "details", "checked_at"]],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No quality checks run yet")

    # ========================================================================
    # Section 13: Pipeline Logs Expander
    # ========================================================================
    with st.expander("📋 Pipeline Logs", expanded=False):
        logs_df = pipeline_logs(engine, limit=50)

        if len(logs_df) > 0:
            st.dataframe(
                logs_df,
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No pipeline logs yet")

    st.divider()
    st.caption(
        f"Last updated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')} | "
        "Refresh page to update"
    )


if __name__ == "__main__":
    main()
