{{ config(
    materialized='view',
    schema='public'
) }}

SELECT
    id,
    engine_id AS unit_number,
    cycle AS time_in_cycles,
    sensor_2 AS T24,
    sensor_3 AS T30,
    sensor_4 AS T50,
    sensor_6 AS P15,
    sensor_7 AS P30,
    sensor_8 AS Nf,
    sensor_9 AS Nc,
    sensor_10 AS Ps30,
    sensor_11 AS phi,
    sensor_12 AS NRf,
    sensor_13 AS NRc,
    sensor_14 AS BPR,
    sensor_15 AS htBleed,
    sensor_16 AS W31,
    sensor_17 AS W32,
    ingested_at
FROM {{ source('pm', 'raw_sensor_data') }}
WHERE
    engine_id IS NOT NULL
    AND cycle IS NOT NULL
    AND sensor_2 IS NOT NULL
