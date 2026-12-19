{{
    config(
        materialized='table',
        engine='MergeTree()',
        order_by='(order_key, product_key)'
    )
}}

-- One Big Table at (order_key, product_key) grain.
-- Uses atomic table materialization so dimension updates are reflected
-- cleanly without duplicate appends.

WITH order_products AS (
    SELECT
        order_key,
        product_key,
        reordered,
        add_to_cart_order
    FROM {{ ref('dim_order') }}
),

dim_products AS (
    SELECT
        product_key,
        product_name,
        department,
        aisle
    FROM {{ ref('dim_products') }}
),

-- Collapse fact_orders to order_key grain so joining to order_products
-- cannot cause an N x N row explosion.
order_details AS (
    SELECT
        order_key,
        any(user_key)               AS user_key,
        any(order_number)           AS order_number,
        any(is_first_order)         AS is_first_order,
        any(order_size_bucket)      AS order_size_bucket,
        any(order_day_of_the_week)  AS order_day_of_the_week,
        any(day_name)               AS day_name,
        any(order_hour_of_day)      AS order_hour_of_day,
        any(day_part)               AS day_part,
        any(is_weekend)             AS is_weekend
    FROM {{ ref('fact_orders') }}
    GROUP BY order_key
)

SELECT
    op.order_key                AS order_key,
    op.product_key              AS product_key,
    od.user_key                 AS user_key,
    od.order_number             AS order_number,
    od.is_first_order           AS is_first_order,
    od.order_size_bucket        AS order_size_bucket,
    od.order_day_of_the_week    AS order_day_of_the_week,
    od.day_name                 AS day_name,
    od.order_hour_of_day        AS order_hour_of_day,
    od.day_part                 AS day_part,
    od.is_weekend               AS is_weekend,
    op.reordered                AS reordered,
    op.add_to_cart_order        AS add_to_cart_order,
    dp.product_name             AS product_name,
    dp.department               AS department,
    dp.aisle                    AS aisle
FROM order_products AS op
LEFT JOIN order_details AS od
    ON op.order_key = od.order_key
LEFT JOIN dim_products AS dp
    ON op.product_key = dp.product_key
