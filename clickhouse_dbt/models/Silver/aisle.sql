{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(aisle_id)'
) }}

WITH cleaned AS (
    SELECT
        toUInt32OrNull(toString(aisle_id)) AS aisle_id,
        trim(aisle)                        AS aisle
    FROM {{ source('bronze', 'aisles') }}
)

SELECT DISTINCT
    assumeNotNull(aisle_id) AS aisle_id,
    assumeNotNull(aisle)    AS aisle
FROM cleaned
WHERE
    aisle_id IS NOT NULL
    AND aisle IS NOT NULL
    AND aisle != ''