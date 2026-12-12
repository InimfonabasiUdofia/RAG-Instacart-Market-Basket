{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(aisle_id)'
) }}

SELECT
    distinct
    aisle_id AS aisle_id,
    trim(aisle) AS aisle

FROM {{ source('bronze', 'aisles') }}


WHERE
    aisle_id IS NOT NULL