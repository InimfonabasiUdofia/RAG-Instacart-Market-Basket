{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(product_id)'
) }}

WITH cleaned AS (
    SELECT
        toUInt64OrNull(toString(product_id))    AS product_id,
        trim(product_name)                      AS product_name,
        toUInt32OrNull(toString(aisle_id))      AS aisle_id,
        toUInt32OrNull(toString(department_id)) AS department_id
    FROM {{ source('bronze', 'products') }}
)

SELECT DISTINCT
    assumeNotNull(product_id)    AS product_id,
    assumeNotNull(product_name)  AS product_name,
    assumeNotNull(aisle_id)      AS aisle_id,
    assumeNotNull(department_id) AS department_id
FROM cleaned
WHERE
    product_id IS NOT NULL
    AND product_name IS NOT NULL
    AND product_name != ''
    AND aisle_id IS NOT NULL
    AND department_id IS NOT NULL