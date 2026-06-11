{{ config(
    materialized='table',
    schema='public',
    unique_key=['engine_id', 'cycle'],
    indexes=[
        {'columns': ['engine_id', 'cycle'], 'unique': True},
        {'columns': ['ingested_at'], 'unique': False},
    ]
) }}

WITH features AS (
    SELECT
        engine_id,
        cycle,
        rul,
        cycle_norm,
        AVG(T24) OVER w5 AS sensor_T24_rolling_mean_5,
        COALESCE(STDDEV(T24) OVER w10, 0) AS sensor_T24_rolling_std_10,
        MIN(T24) OVER w15 AS sensor_T24_rolling_min_15,
        MAX(T24) OVER w15 AS sensor_T24_rolling_max_15,
        T24 - LAG(T24, 1, T24) OVER weng AS sensor_T24_roc,
        SUM(T24) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_T24_cumsum_norm,
        (T24 * 0.33 + COALESCE(LAG(T24, 1) OVER weng, T24) * 0.22
         + COALESCE(LAG(T24, 2) OVER weng, T24) * 0.15
         + COALESCE(LAG(T24, 3) OVER weng, T24) * 0.10
         + COALESCE(LAG(T24, 4) OVER weng, T24) * 0.07) / 0.87 AS sensor_T24_ewm,
        AVG(T30) OVER w5 AS sensor_T30_rolling_mean_5,
        COALESCE(STDDEV(T30) OVER w10, 0) AS sensor_T30_rolling_std_10,
        MIN(T30) OVER w15 AS sensor_T30_rolling_min_15,
        MAX(T30) OVER w15 AS sensor_T30_rolling_max_15,
        T30 - LAG(T30, 1, T30) OVER weng AS sensor_T30_roc,
        SUM(T30) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_T30_cumsum_norm,
        (T30 * 0.33 + COALESCE(LAG(T30, 1) OVER weng, T30) * 0.22
         + COALESCE(LAG(T30, 2) OVER weng, T30) * 0.15
         + COALESCE(LAG(T30, 3) OVER weng, T30) * 0.10
         + COALESCE(LAG(T30, 4) OVER weng, T30) * 0.07) / 0.87 AS sensor_T30_ewm,
        AVG(T50) OVER w5 AS sensor_T50_rolling_mean_5,
        COALESCE(STDDEV(T50) OVER w10, 0) AS sensor_T50_rolling_std_10,
        MIN(T50) OVER w15 AS sensor_T50_rolling_min_15,
        MAX(T50) OVER w15 AS sensor_T50_rolling_max_15,
        T50 - LAG(T50, 1, T50) OVER weng AS sensor_T50_roc,
        SUM(T50) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_T50_cumsum_norm,
        (T50 * 0.33 + COALESCE(LAG(T50, 1) OVER weng, T50) * 0.22
         + COALESCE(LAG(T50, 2) OVER weng, T50) * 0.15
         + COALESCE(LAG(T50, 3) OVER weng, T50) * 0.10
         + COALESCE(LAG(T50, 4) OVER weng, T50) * 0.07) / 0.87 AS sensor_T50_ewm,
        AVG(P15) OVER w5 AS sensor_P15_rolling_mean_5,
        COALESCE(STDDEV(P15) OVER w10, 0) AS sensor_P15_rolling_std_10,
        MIN(P15) OVER w15 AS sensor_P15_rolling_min_15,
        MAX(P15) OVER w15 AS sensor_P15_rolling_max_15,
        P15 - LAG(P15, 1, P15) OVER weng AS sensor_P15_roc,
        SUM(P15) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_P15_cumsum_norm,
        (P15 * 0.33 + COALESCE(LAG(P15, 1) OVER weng, P15) * 0.22
         + COALESCE(LAG(P15, 2) OVER weng, P15) * 0.15
         + COALESCE(LAG(P15, 3) OVER weng, P15) * 0.10
         + COALESCE(LAG(P15, 4) OVER weng, P15) * 0.07) / 0.87 AS sensor_P15_ewm,
        AVG(P30) OVER w5 AS sensor_P30_rolling_mean_5,
        COALESCE(STDDEV(P30) OVER w10, 0) AS sensor_P30_rolling_std_10,
        MIN(P30) OVER w15 AS sensor_P30_rolling_min_15,
        MAX(P30) OVER w15 AS sensor_P30_rolling_max_15,
        P30 - LAG(P30, 1, P30) OVER weng AS sensor_P30_roc,
        SUM(P30) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_P30_cumsum_norm,
        (P30 * 0.33 + COALESCE(LAG(P30, 1) OVER weng, P30) * 0.22
         + COALESCE(LAG(P30, 2) OVER weng, P30) * 0.15
         + COALESCE(LAG(P30, 3) OVER weng, P30) * 0.10
         + COALESCE(LAG(P30, 4) OVER weng, P30) * 0.07) / 0.87 AS sensor_P30_ewm,
        AVG(Nf) OVER w5 AS sensor_Nf_rolling_mean_5,
        COALESCE(STDDEV(Nf) OVER w10, 0) AS sensor_Nf_rolling_std_10,
        MIN(Nf) OVER w15 AS sensor_Nf_rolling_min_15,
        MAX(Nf) OVER w15 AS sensor_Nf_rolling_max_15,
        Nf - LAG(Nf, 1, Nf) OVER weng AS sensor_Nf_roc,
        SUM(Nf) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_Nf_cumsum_norm,
        (Nf * 0.33 + COALESCE(LAG(Nf, 1) OVER weng, Nf) * 0.22
         + COALESCE(LAG(Nf, 2) OVER weng, Nf) * 0.15
         + COALESCE(LAG(Nf, 3) OVER weng, Nf) * 0.10
         + COALESCE(LAG(Nf, 4) OVER weng, Nf) * 0.07) / 0.87 AS sensor_Nf_ewm,
        AVG(Nc) OVER w5 AS sensor_Nc_rolling_mean_5,
        COALESCE(STDDEV(Nc) OVER w10, 0) AS sensor_Nc_rolling_std_10,
        MIN(Nc) OVER w15 AS sensor_Nc_rolling_min_15,
        MAX(Nc) OVER w15 AS sensor_Nc_rolling_max_15,
        Nc - LAG(Nc, 1, Nc) OVER weng AS sensor_Nc_roc,
        SUM(Nc) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_Nc_cumsum_norm,
        (Nc * 0.33 + COALESCE(LAG(Nc, 1) OVER weng, Nc) * 0.22
         + COALESCE(LAG(Nc, 2) OVER weng, Nc) * 0.15
         + COALESCE(LAG(Nc, 3) OVER weng, Nc) * 0.10
         + COALESCE(LAG(Nc, 4) OVER weng, Nc) * 0.07) / 0.87 AS sensor_Nc_ewm,
        AVG(Ps30) OVER w5 AS sensor_Ps30_rolling_mean_5,
        COALESCE(STDDEV(Ps30) OVER w10, 0) AS sensor_Ps30_rolling_std_10,
        MIN(Ps30) OVER w15 AS sensor_Ps30_rolling_min_15,
        MAX(Ps30) OVER w15 AS sensor_Ps30_rolling_max_15,
        Ps30 - LAG(Ps30, 1, Ps30) OVER weng AS sensor_Ps30_roc,
        SUM(Ps30) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_Ps30_cumsum_norm,
        (Ps30 * 0.33 + COALESCE(LAG(Ps30, 1) OVER weng, Ps30) * 0.22
         + COALESCE(LAG(Ps30, 2) OVER weng, Ps30) * 0.15
         + COALESCE(LAG(Ps30, 3) OVER weng, Ps30) * 0.10
         + COALESCE(LAG(Ps30, 4) OVER weng, Ps30) * 0.07) / 0.87 AS sensor_Ps30_ewm,
        AVG(phi) OVER w5 AS sensor_phi_rolling_mean_5,
        COALESCE(STDDEV(phi) OVER w10, 0) AS sensor_phi_rolling_std_10,
        MIN(phi) OVER w15 AS sensor_phi_rolling_min_15,
        MAX(phi) OVER w15 AS sensor_phi_rolling_max_15,
        phi - LAG(phi, 1, phi) OVER weng AS sensor_phi_roc,
        SUM(phi) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_phi_cumsum_norm,
        (phi * 0.33 + COALESCE(LAG(phi, 1) OVER weng, phi) * 0.22
         + COALESCE(LAG(phi, 2) OVER weng, phi) * 0.15
         + COALESCE(LAG(phi, 3) OVER weng, phi) * 0.10
         + COALESCE(LAG(phi, 4) OVER weng, phi) * 0.07) / 0.87 AS sensor_phi_ewm,
        AVG(NRf) OVER w5 AS sensor_NRf_rolling_mean_5,
        COALESCE(STDDEV(NRf) OVER w10, 0) AS sensor_NRf_rolling_std_10,
        MIN(NRf) OVER w15 AS sensor_NRf_rolling_min_15,
        MAX(NRf) OVER w15 AS sensor_NRf_rolling_max_15,
        NRf - LAG(NRf, 1, NRf) OVER weng AS sensor_NRf_roc,
        SUM(NRf) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_NRf_cumsum_norm,
        (NRf * 0.33 + COALESCE(LAG(NRf, 1) OVER weng, NRf) * 0.22
         + COALESCE(LAG(NRf, 2) OVER weng, NRf) * 0.15
         + COALESCE(LAG(NRf, 3) OVER weng, NRf) * 0.10
         + COALESCE(LAG(NRf, 4) OVER weng, NRf) * 0.07) / 0.87 AS sensor_NRf_ewm,
        AVG(NRc) OVER w5 AS sensor_NRc_rolling_mean_5,
        COALESCE(STDDEV(NRc) OVER w10, 0) AS sensor_NRc_rolling_std_10,
        MIN(NRc) OVER w15 AS sensor_NRc_rolling_min_15,
        MAX(NRc) OVER w15 AS sensor_NRc_rolling_max_15,
        NRc - LAG(NRc, 1, NRc) OVER weng AS sensor_NRc_roc,
        SUM(NRc) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_NRc_cumsum_norm,
        (NRc * 0.33 + COALESCE(LAG(NRc, 1) OVER weng, NRc) * 0.22
         + COALESCE(LAG(NRc, 2) OVER weng, NRc) * 0.15
         + COALESCE(LAG(NRc, 3) OVER weng, NRc) * 0.10
         + COALESCE(LAG(NRc, 4) OVER weng, NRc) * 0.07) / 0.87 AS sensor_NRc_ewm,
        AVG(BPR) OVER w5 AS sensor_BPR_rolling_mean_5,
        COALESCE(STDDEV(BPR) OVER w10, 0) AS sensor_BPR_rolling_std_10,
        MIN(BPR) OVER w15 AS sensor_BPR_rolling_min_15,
        MAX(BPR) OVER w15 AS sensor_BPR_rolling_max_15,
        BPR - LAG(BPR, 1, BPR) OVER weng AS sensor_BPR_roc,
        SUM(BPR) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_BPR_cumsum_norm,
        (BPR * 0.33 + COALESCE(LAG(BPR, 1) OVER weng, BPR) * 0.22
         + COALESCE(LAG(BPR, 2) OVER weng, BPR) * 0.15
         + COALESCE(LAG(BPR, 3) OVER weng, BPR) * 0.10
         + COALESCE(LAG(BPR, 4) OVER weng, BPR) * 0.07) / 0.87 AS sensor_BPR_ewm,
        AVG(htBleed) OVER w5 AS sensor_htBleed_rolling_mean_5,
        COALESCE(STDDEV(htBleed) OVER w10, 0) AS sensor_htBleed_rolling_std_10,
        MIN(htBleed) OVER w15 AS sensor_htBleed_rolling_min_15,
        MAX(htBleed) OVER w15 AS sensor_htBleed_rolling_max_15,
        htBleed - LAG(htBleed, 1, htBleed) OVER weng AS sensor_htBleed_roc,
        SUM(htBleed) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_htBleed_cumsum_norm,
        (htBleed * 0.33 + COALESCE(LAG(htBleed, 1) OVER weng, htBleed) * 0.22
         + COALESCE(LAG(htBleed, 2) OVER weng, htBleed) * 0.15
         + COALESCE(LAG(htBleed, 3) OVER weng, htBleed) * 0.10
         + COALESCE(LAG(htBleed, 4) OVER weng, htBleed) * 0.07) / 0.87 AS sensor_htBleed_ewm,
        AVG(W31) OVER w5 AS sensor_W31_rolling_mean_5,
        COALESCE(STDDEV(W31) OVER w10, 0) AS sensor_W31_rolling_std_10,
        MIN(W31) OVER w15 AS sensor_W31_rolling_min_15,
        MAX(W31) OVER w15 AS sensor_W31_rolling_max_15,
        W31 - LAG(W31, 1, W31) OVER weng AS sensor_W31_roc,
        SUM(W31) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_W31_cumsum_norm,
        (W31 * 0.33 + COALESCE(LAG(W31, 1) OVER weng, W31) * 0.22
         + COALESCE(LAG(W31, 2) OVER weng, W31) * 0.15
         + COALESCE(LAG(W31, 3) OVER weng, W31) * 0.10
         + COALESCE(LAG(W31, 4) OVER weng, W31) * 0.07) / 0.87 AS sensor_W31_ewm,
        AVG(W32) OVER w5 AS sensor_W32_rolling_mean_5,
        COALESCE(STDDEV(W32) OVER w10, 0) AS sensor_W32_rolling_std_10,
        MIN(W32) OVER w15 AS sensor_W32_rolling_min_15,
        MAX(W32) OVER w15 AS sensor_W32_rolling_max_15,
        W32 - LAG(W32, 1, W32) OVER weng AS sensor_W32_roc,
        SUM(W32) OVER wcum / NULLIF(ROW_NUMBER() OVER weng, 0) AS sensor_W32_cumsum_norm,
        (W32 * 0.33 + COALESCE(LAG(W32, 1) OVER weng, W32) * 0.22
         + COALESCE(LAG(W32, 2) OVER weng, W32) * 0.15
         + COALESCE(LAG(W32, 3) OVER weng, W32) * 0.10
         + COALESCE(LAG(W32, 4) OVER weng, W32) * 0.07) / 0.87 AS sensor_W32_ewm,
        ingested_at
    FROM {{ ref('cleaned_sensor_data') }}
    WINDOW
        w5 AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 4 PRECEDING AND CURRENT ROW),
        w10 AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 9 PRECEDING AND CURRENT ROW),
        w15 AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN 14 PRECEDING AND CURRENT ROW),
        wcum AS (PARTITION BY engine_id ORDER BY cycle ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW),
        weng AS (PARTITION BY engine_id ORDER BY cycle)
)
SELECT
    ROW_NUMBER() OVER (ORDER BY engine_id, cycle) AS id,
    * 
FROM features
