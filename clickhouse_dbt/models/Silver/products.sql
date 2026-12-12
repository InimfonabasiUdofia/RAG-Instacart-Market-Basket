{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(product_id)'
) }}

SELECT
distinct
    toUInt64(product_id) AS product_id,

    trim(product_name) AS product_name,

    aisle_id AS aisle_id,
    department_id AS department_id

FROM {{ source('bronze', 'products') }}

WHERE
    product_id IS NOT NULL
    AND product_name IS NOT NULL