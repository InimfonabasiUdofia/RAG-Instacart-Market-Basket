
{{
    config(
        materialized='incremental',
        unique_key='order_key',
        incremental_strategy='delete+insert',
        engine='MergeTree',
        order_by='order_key , user_key , product_key'
    )
}}

WITH order_sizes AS (
    SELECT
        order_id,
        product_id,
        count() OVER (
            PARTITION BY order_id
        ) AS total_items
    FROM {{ ref('order_products') }}
),

order_data AS (
    SELECT 
        o.order_id AS order_key,
        o.user_id AS user_key,
        s.product_id AS product_key,
        o.order_number,

        toUInt8(o.order_number = 1) AS is_first_order,

        CASE
            WHEN coalesce(s.total_items, 0) <= 5 THEN 'Small'
            WHEN coalesce(s.total_items, 0) <= 10 THEN 'Medium'
            WHEN coalesce(s.total_items, 0) <= 20 THEN 'Large'
            ELSE 'Very Large'
        END AS order_size_bucket,

        o.order_dow AS order_day_of_the_week,

        CASE o.order_dow
            WHEN 0 THEN 'Sunday'
            WHEN 1 THEN 'Monday'
            WHEN 2 THEN 'Tuesday'
            WHEN 3 THEN 'Wednesday'
            WHEN 4 THEN 'Thursday'
            WHEN 5 THEN 'Friday'
            WHEN 6 THEN 'Saturday'
            ELSE 'Unknown'
        END AS day_name,

        o.order_hour_of_day,

        CASE
            WHEN o.order_hour_of_day BETWEEN 5 AND 11
                THEN 'Morning'
            WHEN o.order_hour_of_day BETWEEN 12 AND 16
                THEN 'Afternoon'
            WHEN o.order_hour_of_day BETWEEN 17 AND 20
                THEN 'Evening'
            ELSE 'Night'
        END AS day_part,

        toUInt8(o.order_dow IN (0, 6)) AS is_weekend

    FROM {{ ref('order') }} AS o

    LEFT JOIN order_sizes AS s
        ON toUInt64(o.order_id) = toUInt64(s.order_id)
   
)

SELECT *
FROM order_data

{% if is_incremental() %}
WHERE order_key IN (
    SELECT order_id
    FROM {{ ref('order') }}
)
{% endif %}
