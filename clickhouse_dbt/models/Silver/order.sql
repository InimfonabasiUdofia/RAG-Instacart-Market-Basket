{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(user_id, order_number, order_id)'
) }}

SELECT
distinct
    order_id AS order_id,
    user_id AS user_id,
    lower(trim(eval_set)) AS eval_set,
    order_number AS order_number,
    toUInt8(order_dow) AS order_dow,
    toUInt8(order_hour_of_day) AS order_hour_of_day,
    toNullable(toFloat32OrNull(
        toString(days_since_prior_order)
    )) AS days_since_prior_order

FROM {{ source('bronze', 'orders') }}

WHERE
    order_id IS NOT NULL
    AND user_id IS NOT NULL
    AND order_number IS NOT NULL