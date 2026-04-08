# ADR-002 — Drift Detection Strategy

**Status:** Accepted  
**Date:** 2025-01  

---

## Context

We need to detect when the incoming sensor distribution has shifted relative to the training reference distribution. An earlier iteration used Evidently AI exclusively. The current iteration uses MLflow + scipy. We are now adding Evidently AI back as a complementary layer.

## Decision

### Layer 1 — Real-time Operational Counter (scipy + MLflow)
- **Runs every DAG execution** (every 30 min)
- For each feature column: `scipy.stats.ks_2samp(reference_500_rows, current_500_rows)`
- `drift_share = drifted_columns / total_columns`  
- `overall_drift_detected = drift_share > 0.3`
- Increments `consecutive_drift_windows` Airflow Variable
- Auto-triggers retrain when `consecutive_drift_windows >= DRIFT_N_WINDOWS`
- Logs `drift_share` + per-feature KS statistics as MLflow metrics → time-series visible in MLflow UI
- Inserts into `model_metrics` Supabase table

### Layer 2 — Visual Report Generation (Evidently AI)
- **Runs every DAG execution** alongside Layer 1
- Generates `DataDriftPreset` report (HTML + JSON)
- Generates `RegressionPreset` report (HTML + JSON) using predictions vs ground-truth RUL
- Saves reports to `mlruns/evidently_reports/{dag_run_id}/`
- Logs report files as MLflow artifacts → accessible via MLflow UI
- Does NOT affect retrain triggering (Layer 1 owns that logic)
- Provides human-readable drift audit trail

### Why Both?
| Concern | scipy Layer | Evidently Layer |
|---|---|---|
| Retrain trigger | ✅ Yes | ❌ No |
| Per-feature statistics | ✅ KS stat + p-value | ✅ Richer report |
| Visual HTML report | ❌ No | ✅ Yes |
| MLflow artifact | ✅ Metrics | ✅ HTML files |
| Latency overhead | Low | Medium |

## DRIFT_THRESHOLD env var clarification
- Used by scipy layer as a **p-value threshold** for KS test
- Low p-value = distributions differ significantly = column is "drifted"
- Default: `0.05` (standard statistical significance)
- Evidently uses its own internal thresholds per `DataDriftPreset` settings

## Consequences
- `evidently==0.4.30` added to `airflow/requirements.txt`
- Monitor task imports both `scipy.stats` and `evidently.report.Report`
- `mlruns/evidently_reports/` directory created at runtime, gitignored
