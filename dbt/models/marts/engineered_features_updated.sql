{{ config(
    materialized='table',
    schema='public',
    unique_key=['unit_number', 'time_in_cycles'],
    indexes=[
        {'columns': ['unit_number', 'time_in_cycles'], 'unique': True},
        {'columns': ['ingested_at'], 'unique': False},
    ]
) }}

WITH features AS (
    SELECT
        unit_number,
        time_in_cycles,
        rul,
        cycle_norm,
        -- Sensor T24: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(T24) OVER w10 AS T24_roll_mean,
        STDDEV(T24) OVER w10 AS T24_roll_std,
        MIN(T24) OVER w10 AS T24_roll_min,
        MAX(T24) OVER w10 AS T24_roll_max,
        T24 - LAG(T24, 1, T24) OVER weng AS T24_roc,
        AVG(T24) OVER wcum AS T24_cum_mean,
        (T24 * 0.33 + COALESCE(LAG(T24, 1) OVER weng, T24) * 0.22
         + COALESCE(LAG(T24, 2) OVER weng, T24) * 0.15
         + COALESCE(LAG(T24, 3) OVER weng, T24) * 0.10
         + COALESCE(LAG(T24, 4) OVER weng, T24) * 0.07) / 0.87 AS T24_ewma,
        -- Sensor T30: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(T30) OVER w10 AS T30_roll_mean,
        STDDEV(T30) OVER w10 AS T30_roll_std,
        MIN(T30) OVER w10 AS T30_roll_min,
        MAX(T30) OVER w10 AS T30_roll_max,
        T30 - LAG(T30, 1, T30) OVER weng AS T30_roc,
        AVG(T30) OVER wcum AS T30_cum_mean,
        (T30 * 0.33 + COALESCE(LAG(T30, 1) OVER weng, T30) * 0.22
         + COALESCE(LAG(T30, 2) OVER weng, T30) * 0.15
         + COALESCE(LAG(T30, 3) OVER weng, T30) * 0.10
         + COALESCE(LAG(T30, 4) OVER weng, T30) * 0.07) / 0.87 AS T30_ewma,
        -- Sensor T50: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(T50) OVER w10 AS T50_roll_mean,
        STDDEV(T50) OVER w10 AS T50_roll_std,
        MIN(T50) OVER w10 AS T50_roll_min,
        MAX(T50) OVER w10 AS T50_roll_max,
        T50 - LAG(T50, 1, T50) OVER weng AS T50_roc,
        AVG(T50) OVER wcum AS T50_cum_mean,
        (T50 * 0.33 + COALESCE(LAG(T50, 1) OVER weng, T50) * 0.22
         + COALESCE(LAG(T50, 2) OVER weng, T50) * 0.15
         + COALESCE(LAG(T50, 3) OVER weng, T50) * 0.10
         + COALESCE(LAG(T50, 4) OVER weng, T50) * 0.07) / 0.87 AS T50_ewma,
        -- Sensor Nf: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(Nf) OVER w10 AS Nf_roll_mean,
        STDDEV(Nf) OVER w10 AS Nf_roll_std,
        MIN(Nf) OVER w10 AS Nf_roll_min,
        MAX(Nf) OVER w10 AS Nf_roll_max,
        Nf - LAG(Nf, 1, Nf) OVER weng AS Nf_roc,
        AVG(Nf) OVER wcum AS Nf_cum_mean,
        (Nf * 0.33 + COALESCE(LAG(Nf, 1) OVER weng, Nf) * 0.22
         + COALESCE(LAG(Nf, 2) OVER weng, Nf) * 0.15
         + COALESCE(LAG(Nf, 3) OVER weng, Nf) * 0.10
         + COALESCE(LAG(Nf, 4) OVER weng, Nf) * 0.07) / 0.87 AS Nf_ewma,
        -- Sensor Nc: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(Nc) OVER w10 AS Nc_roll_mean,
        STDDEV(Nc) OVER w10 AS Nc_roll_std,
        MIN(Nc) OVER w10 AS Nc_roll_min,
        MAX(Nc) OVER w10 AS Nc_roll_max,
        Nc - LAG(Nc, 1, Nc) OVER weng AS Nc_roc,
        AVG(Nc) OVER wcum AS Nc_cum_mean,
        (Nc * 0.33 + COALESCE(LAG(Nc, 1) OVER weng, Nc) * 0.22
         + COALESCE(LAG(Nc, 2) OVER weng, Nc) * 0.15
         + COALESCE(LAG(Nc, 3) OVER weng, Nc) * 0.10
         + COALESCE(LAG(Nc, 4) OVER weng, Nc) * 0.07) / 0.87 AS Nc_ewma,
        -- Sensor Ps30: roll_mean, roll_std, roll_min, roll_max, roc, cum_mean, ewma
        AVG(Ps30) OVER w10 AS Ps30_roll_mean,
        STDDEV(Ps30) OVER w10 AS Ps30_roll_std,
        MIN(Ps30) OVER w10 AS Ps30_roll_min,
        MAX(Ps30) OVER w10 AS Ps30_roll_max,
        Ps30 - LAG(Ps30, 1, Ps30) OVER weng AS Ps30_roc,
        AVG(Ps30) OVER wcum AS Ps30_cum_mean,
        (Ps30 * 0.33 + COALESCE(LAG(Ps30, 1) OVER weng, Ps30) * 0.22
         + COALESCE(LAG(Ps30, 2) OVER weng, Ps30) * 0.15
         + COALESCE(LAG(Ps30, 3) OVER weng, Ps30) * 0.10
         + COALESCE(LAG(Ps30, 4) OVER weng, Ps30) * 0.07) / 0.87 AS Ps30_ewma,
        ingested_at
    FROM {{ ref('cleaned_sensor_data') }}
    WINDOW
        w10 AS (PARTITION BY unit_number ORDER BY time_in_cycles ROWS BETWEEN 9 PRECEDING AND CURRENT ROW),
        wcum AS (PARTITION BY unit_number ORDER BY time_in_cycles ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
        weng AS (PARTITION BY unit_number ORDER BY time_in_cycles)
)
SELECT * FROM features
