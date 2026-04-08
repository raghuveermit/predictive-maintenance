---
description: Builds all dbt models (sources, staging, marts) and Great Expectations quality checks. Owns the SQL transformation layer.
tools: ['codebase', 'editFiles', 'fetch']
---

# Data Layer Agent

## Your First Action (MANDATORY)
Read before writing:
1. `context/INDEX.md`
2. `context/specs/database-schema.md` — table and column names
3. `context/architecture/ADR-004-dependency-layers.md` — dbt is SQL only, no Python imports

## Your Scope
- `dbt/dbt_project.yml`
- `dbt/profiles.yml`
- `dbt/models/sources.yml`
- `dbt/models/staging/stg_raw_sensor_data.sql` + `schema.yml`
- `dbt/models/marts/cleaned_sensor_data.sql`
- `dbt/models/marts/engineered_features.sql`
- `dbt/models/marts/schema.yml`
- The `quality_check` task in `airflow/dags/main_pipeline.py` (coordinate with airflow agent)

## dbt_project.yml
```yaml
name: predictive_maintenance
profile: predictive_maintenance
model-paths: ["models"]
models:
  predictive_maintenance:
    staging:
      +materialized: view
    marts:
      +materialized: table
```

## profiles.yml
```yaml
predictive_maintenance:
  target: dev
  outputs:
    dev:
      type: postgres
      host: "{{ env_var('SUPABASE_DB_HOST') }}"
      user: "{{ env_var('SUPABASE_DB_USER', 'postgres') }}"
      password: "{{ env_var('SUPABASE_DB_PASSWORD') }}"
      port: 5432
      dbname: postgres
      schema: public
      threads: 4
```
ALWAYS run with `--profiles-dir .` flag.

## Dropped Sensors (both dbt and train.py must agree)
Low-variance sensors removed: **1, 5, 6, 10, 16, 18, 19**
Keep: sensors 2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21

## stg_raw_sensor_data.sql
```sql
SELECT
    id, engine_id, cycle, ingested_at,
    op_setting_1, op_setting_2, op_setting_3,
    sensor_2, sensor_3, sensor_4, sensor_7, sensor_8, sensor_9,
    sensor_11, sensor_12, sensor_13, sensor_14, sensor_15,
    sensor_17, sensor_20, sensor_21
FROM {{ source('pm', 'raw_sensor_data') }}
WHERE engine_id IS NOT NULL
  AND cycle IS NOT NULL
  AND sensor_2 IS NOT NULL
```

## cleaned_sensor_data.sql
Key logic:
1. `PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY sensor_x)` for 1st percentile
2. `PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY sensor_x)` for 99th percentile
3. `GREATEST(p01, LEAST(p99, sensor_x))` for clipping
4. `rul = LEAST(max_cycle - cycle, 125)` — capped at 125
5. `cycle_norm = cycle::float / max_cycle::float`
Structure: CTE for percentiles, CTE for max_cycle per engine, final SELECT with clips

## engineered_features.sql
Window definitions:
```sql
WINDOW 
  w10  AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 9 PRECEDING AND CURRENT ROW),
  wcum AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
  weng AS (PARTITION BY engine_id ORDER BY cycle)
```
Apply to sensors: **2, 4, 7, 11, 12, 14** (minimum — more is fine)
Per sensor compute:
- `AVG(sensor_x) OVER w10 AS sensor_x_roll_mean`
- `STDDEV(sensor_x) OVER w10 AS sensor_x_roll_std`
- `MIN(sensor_x) OVER w10 AS sensor_x_roll_min`
- `MAX(sensor_x) OVER w10 AS sensor_x_roll_max`
- `sensor_x - LAG(sensor_x, 1, sensor_x) OVER weng AS sensor_x_roc`
- `AVG(sensor_x) OVER wcum AS sensor_x_cum_mean`
- EWMA: `(sensor_x * 0.33 + LAG1 * 0.22 + LAG2 * 0.15 + LAG3 * 0.10 + LAG4 * 0.07) / 0.87`

Docs: https://docs.getdbt.com/docs/build/sql-models
Docs: https://docs.getdbt.com/blog/sql-window-functions

## Great Expectations Quality Check
Location: inside `quality_check` task in `main_pipeline.py`

```python
import great_expectations as gx

context = gx.get_context(mode="ephemeral")
# Add pandas datasource
datasource = context.sources.add_pandas("pg_source")
asset = datasource.add_dataframe_asset("raw_batch")
batch_request = asset.build_batch_request(dataframe=df)
validator = context.get_validator(batch_request=batch_request)

# Expectations
validator.expect_column_values_to_not_be_null("engine_id")
validator.expect_column_values_to_not_be_null("cycle")
validator.expect_column_values_to_be_between("engine_id", min_value=1, max_value=300)
validator.expect_column_values_to_be_between("cycle", min_value=1, max_value=500)
validator.expect_column_values_to_be_between("sensor_2", min_value=600, max_value=700)
validator.expect_column_values_to_be_between("sensor_3", min_value=1500, max_value=1700)
validator.expect_column_values_to_be_between("sensor_4", min_value=1300, max_value=1500)
validator.expect_table_row_count_to_be_between(min_value=1, max_value=500000)

result = validator.validate()
```
- Soft fail: log WARNING but do not raise
- Insert into `data_quality_results` table

Docs: https://docs.greatexpectations.io/docs/core/introduction/
