{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(order_id, add_to_cart_order, product_id)'
) }}

WITH cleaned AS (
    SELECT
        toUInt64OrNull(toString(order_id))          AS order_id,
        toUInt64OrNull(toString(product_id))        AS product_id,
        toUInt32OrNull(toString(add_to_cart_order)) AS add_to_cart_order,
        toUInt8OrNull(toString(reordered))          AS reordered
    FROM {{ source('bronze', 'order_products') }}
)

SELECT DISTINCT
    assumeNotNull(order_id)          AS order_id,
    assumeNotNull(product_id)        AS product_id,
    assumeNotNull(add_to_cart_order) AS add_to_cart_order,
    assumeNotNull(reordered)         AS reordered
FROM cleaned
WHERE
    order_id IS NOT NULL
    AND product_id IS NOT NULL
    AND add_to_cart_order IS NOT NULL
    AND add_to_cart_order >= 1
    AND reordered IN (0, 1)