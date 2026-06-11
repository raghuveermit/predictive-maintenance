{{ config(
    materialized='view',
    schema='public'
) }}

SELECT *
FROM {{ ref('engineered_features') }}
