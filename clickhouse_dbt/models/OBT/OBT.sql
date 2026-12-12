

{{
    config(
        materialized='incremental',
        incremental_strategy='append',
        engine='MergeTree',
        order_by=['order_key', 'product_key']
    )
}}

WITH order_products AS (

    SELECT
        order_key AS order_key,
        product_key AS product_key,
        reordered,
        add_to_cart_order

    FROM {{ ref('dim_order') }}

),

dim_products AS (

    SELECT
        toUInt64(product_key) AS product_key,
        product_name,
        department,
        aisle

    FROM {{ ref('dim_products') }}

),

order_details AS (

    SELECT
        order_key AS order_key,
      user_key AS user_key,
        order_number,
        is_first_order,
        order_size_bucket,
        order_day_of_the_week,
        day_name,
        order_hour_of_day,
        day_part,
        is_weekend

    FROM {{ ref('fact_orders') }}

)

SELECT

    op.order_key                AS order_key,
op.product_key              AS product_key,
od.user_key AS user_key,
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

{% if is_incremental() %}

WHERE op.order_key IN (
    SELECT order_key
    FROM {{ this }}
)

{% endif %}
