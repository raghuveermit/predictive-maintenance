{{ config(
    materialized='view',
    schema='public'
) }}

SELECT
    id,
    engine_id AS unit_number,
    cycle AS time_in_cycles,
    sensor_6 AS T24,
    sensor_7 AS T30,
    sensor_8 AS T50,
    sensor_15 AS P15,
    sensor_11 AS P30,
    sensor_12 AS Nf,
    sensor_13 AS Nc,
    sensor_14 AS Ps30,
    sensor_9 AS phi,
    sensor_17 AS NRf,
    sensor_18 AS NRc,
    sensor_19 AS BPR,
    sensor_20 AS htBleed,
    sensor_24 AS W31,
    sensor_25 AS W32,
    ingested_at
FROM {{ source('pm', 'raw_sensor_data') }}
WHERE
    engine_id IS NOT NULL
    AND cycle IS NOT NULL
    AND sensor_12 IS NOT NULL
