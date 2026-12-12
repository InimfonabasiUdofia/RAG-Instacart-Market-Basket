{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(order_id, add_to_cart_order, product_id)'
) }}

SELECT distinct
    order_id,
    toUInt64(product_id) as product_id,
    add_to_cart_order,
    reordered

FROM {{ source('bronze', 'order_products') }}

WHERE
    order_id IS NOT NULL
    AND product_id IS NOT NULL
    AND add_to_cart_order IS NOT NULL