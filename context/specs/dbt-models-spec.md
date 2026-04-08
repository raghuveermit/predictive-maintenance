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
- Drops low-variance sensors from column list
- WHERE: `engine_id IS NOT NULL AND cycle IS NOT NULL AND sensor_2 IS NOT NULL`

## cleaned_sensor_data
- Materialization: `table`
- CTEs required:
  1. `percentiles`: compute p01 and p99 for each kept sensor
  2. `max_cycles`: `SELECT engine_id, MAX(cycle) AS max_cycle FROM stg GROUP BY engine_id`
  3. Final SELECT joins staging + percentiles + max_cycles
- Key computed columns:
  - `rul = LEAST(max_cycle - cycle, 125)` — capped at 125
  - `cycle_norm = cycle::float / max_cycle::float`
  - Each sensor clipped: `GREATEST(p01_val, LEAST(p99_val, sensor_x))`

## engineered_features
- Materialization: `table`
- Source: `{{ ref('cleaned_sensor_data') }}`
- Window definitions (named in a WINDOW clause at end of query):
  ```sql
  WINDOW
    w10  AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 9 PRECEDING AND CURRENT ROW),
    wcum AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
    weng AS (PARTITION BY engine_id ORDER BY cycle)
  ```
- Apply to sensors: 2, 4, 7, 11, 12, 14 (minimum)
- Features per sensor:
  - `sensor_X_roll_mean`: `AVG(sensor_X) OVER w10`
  - `sensor_X_roll_std`: `STDDEV(sensor_X) OVER w10`
  - `sensor_X_roll_min`: `MIN(sensor_X) OVER w10`
  - `sensor_X_roll_max`: `MAX(sensor_X) OVER w10`
  - `sensor_X_roc`: `sensor_X - LAG(sensor_X, 1, sensor_X) OVER weng`
  - `sensor_X_cum_mean`: `AVG(sensor_X) OVER wcum`
  - `sensor_X_ewma`: weighted sum with alpha≈0.33 over 5 lags (normalize by weight sum 0.87)
- Pass-through columns: `engine_id, cycle, rul, cycle_norm`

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
