{{ config(
    materialized='table',
    schema='public',
    unique_key='id',
    indexes=[
        {'columns': ['engine_id', 'cycle'], 'unique': False},
        {'columns': ['ingested_at'], 'unique': False},
    ]
) }}

WITH percentiles AS (
    SELECT
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY T24) AS p01_T24,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY T24) AS p99_T24,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY T30) AS p01_T30,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY T30) AS p99_T30,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY T50) AS p01_T50,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY T50) AS p99_T50,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY P15) AS p01_P15,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY P15) AS p99_P15,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY P30) AS p01_P30,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY P30) AS p99_P30,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY Nf) AS p01_Nf,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY Nf) AS p99_Nf,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY Nc) AS p01_Nc,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY Nc) AS p99_Nc,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY Ps30) AS p01_Ps30,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY Ps30) AS p99_Ps30,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY phi) AS p01_phi,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY phi) AS p99_phi,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY NRf) AS p01_NRf,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY NRf) AS p99_NRf,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY NRc) AS p01_NRc,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY NRc) AS p99_NRc,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY BPR) AS p01_BPR,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY BPR) AS p99_BPR,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY htBleed) AS p01_htBleed,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY htBleed) AS p99_htBleed,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY W31) AS p01_W31,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY W31) AS p99_W31,
        PERCENTILE_CONT(0.01) WITHIN GROUP (ORDER BY W32) AS p01_W32,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY W32) AS p99_W32
    FROM {{ ref('stg_raw_sensor_data') }}
),
max_cycles AS (
    SELECT
        unit_number AS engine_id,
        MAX(time_in_cycles) AS max_cycle
    FROM {{ ref('stg_raw_sensor_data') }}
    GROUP BY unit_number
)
SELECT
    stg.id,
    stg.unit_number AS engine_id,
    stg.time_in_cycles AS cycle,
    LEAST(mc.max_cycle - stg.time_in_cycles, {{ var('rul_max') }}) AS rul,
    (stg.time_in_cycles::FLOAT / mc.max_cycle::FLOAT) AS cycle_norm,
    GREATEST(p.p01_T24, LEAST(p.p99_T24, stg.T24)) AS T24,
    GREATEST(p.p01_T30, LEAST(p.p99_T30, stg.T30)) AS T30,
    GREATEST(p.p01_T50, LEAST(p.p99_T50, stg.T50)) AS T50,
    GREATEST(p.p01_P15, LEAST(p.p99_P15, stg.P15)) AS P15,
    GREATEST(p.p01_P30, LEAST(p.p99_P30, stg.P30)) AS P30,
    GREATEST(p.p01_Nf, LEAST(p.p99_Nf, stg.Nf)) AS Nf,
    GREATEST(p.p01_Nc, LEAST(p.p99_Nc, stg.Nc)) AS Nc,
    GREATEST(p.p01_Ps30, LEAST(p.p99_Ps30, stg.Ps30)) AS Ps30,
    GREATEST(p.p01_phi, LEAST(p.p99_phi, stg.phi)) AS phi,
    GREATEST(p.p01_NRf, LEAST(p.p99_NRf, stg.NRf)) AS NRf,
    GREATEST(p.p01_NRc, LEAST(p.p99_NRc, stg.NRc)) AS NRc,
    GREATEST(p.p01_BPR, LEAST(p.p99_BPR, stg.BPR)) AS BPR,
    GREATEST(p.p01_htBleed, LEAST(p.p99_htBleed, stg.htBleed)) AS htBleed,
    GREATEST(p.p01_W31, LEAST(p.p99_W31, stg.W31)) AS W31,
    GREATEST(p.p01_W32, LEAST(p.p99_W32, stg.W32)) AS W32,
    stg.ingested_at
FROM {{ ref('stg_raw_sensor_data') }} stg
CROSS JOIN percentiles p
JOIN max_cycles mc ON stg.unit_number = mc.engine_id
