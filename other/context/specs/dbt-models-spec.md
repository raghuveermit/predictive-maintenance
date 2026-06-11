# dbt Models Specification

> Used by: data-layer agent, airflow agent (for BashOperator commands)

## Model Execution Order
```
sources (raw_sensor_data) 
  → stg_raw_sensor_data (view)
  → cleaned_sensor_data (table)
  → engineered_features (table)
```
This order is enforced automatically by `{{ ref() }}` dependencies.

## Low-Variance Sensors Dropped
Sensors **1, 5, 6, 10, 16, 18, 19** are near-constant in FD001 per CMAPSS literature.
**Must match the drop list in `ml/train.py`.**

## stg_raw_sensor_data
- Materialization: `view`
- Source: `{{ source('pm', 'raw_sensor_data') }}`
- Columns selected: id, engine_id, cycle, T24, T30, T50, P15, P30, Nf, Nc, Ps30, phi, NRf, NRc, BPR, htBleed, W31, W32, ingested_at
- WHERE clause filters out nulls on engine_id, cycle, and T24
- Result: Clean 15-sensor view (low-variance sensors T2, P2, farB, epr, Nf_dmd, PCNfR_dmd excluded)

## cleaned_sensor_data
- Materialization: `table`
- Unique key: `['engine_id', 'cycle']`
- CTEs required:
  1. `percentiles`: compute p01 and p99 for each of 15 kept sensors (T24, T30, T50, P15, P30, Nf, Nc, Ps30, phi, NRf, NRc, BPR, htBleed, W31, W32)
  2. `max_cycles`: `SELECT engine_id, MAX(cycle) AS max_cycle FROM stg GROUP BY engine_id`
  3. Final SELECT joins staging + percentiles + max_cycles
- Key computed columns:
  - `rul = LEAST(max_cycle - cycle, {{ var('rul_max') }})` — capped at 125
  - `cycle_norm = cycle::float / max_cycle::float`
  - Each sensor clipped: `GREATEST(p01_val, LEAST(p99_val, sensor_x))`
- Result columns: id, engine_id, cycle, rul, cycle_norm, [15 sensors], ingested_at

## engineered_features
- Materialization: `table`
- Unique key: `['engine_id', 'cycle']`
- Source: `{{ ref('cleaned_sensor_data') }}`
- **105 engineered features generated**: 15 sensors × 7 transformations each
- Window definitions (named in a WINDOW clause at end of query):
  ```sql
  WINDOW
    w5  AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 4 PRECEDING AND CURRENT ROW),
    w10 AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 9 PRECEDING AND CURRENT ROW),
    w15 AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 14 PRECEDING AND CURRENT ROW),
    wcum AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
    weng AS (PARTITION BY engine_id ORDER BY cycle)
  ```
- 15 sensors: T24, T30, T50, P15, P30, Nf, Nc, Ps30, phi, NRf, NRc, BPR, htBleed, W31, W32
- 7 transformations per sensor:
  1. `sensor_X_rolling_mean_5`: `AVG(sensor_X) OVER w5`
  2. `sensor_X_rolling_std_10`: `STDDEV(sensor_X) OVER w10` (coalesced to 0)
  3. `sensor_X_rolling_min_15`: `MIN(sensor_X) OVER w15`
  4. `sensor_X_rolling_max_15`: `MAX(sensor_X) OVER w15`
  5. `sensor_X_roc`: `sensor_X - LAG(sensor_X, 1, sensor_X) OVER weng`
  6. `sensor_X_cumsum_norm`: `SUM(sensor_X) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0)`
  7. `sensor_X_ewm`: weighted exponential moving average with alpha≈0.33 (5-lag weighted sum, normalized by 0.87)
- Pass-through columns: `engine_id, cycle, rul, cycle_norm`
- Result: 105 feature columns + 4 meta columns = 109 total columns

## dbt Test Commands (used by BashOperator in Airflow)
```bash
cd /opt/airflow/dbt && dbt run  --profiles-dir . --project-dir . --target dev 2>&1
cd /opt/airflow/dbt && dbt test --profiles-dir . --project-dir . --target dev 2>&1
```
- Always `2>&1` to capture stderr in Airflow task logs
- Never `--full-refresh` in the DAG

## Schema Tests (schema.yml)

### stg_raw_sensor_data/schema.yml
- `engine_id`: not_null
- `cycle`: not_null
- `id`: not_null, unique

### marts/schema.yml
- cleaned_sensor_data: `rul` not_null, `rul` accepted_range 0–125, `cycle_norm` accepted_range 0.0–1.0
- engineered_features: `engine_id` not_null, `cycle` not_null, `sensor_2_roll_mean` not_null, `cycle_norm` not_null
