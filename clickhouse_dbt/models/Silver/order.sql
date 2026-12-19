{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(user_id, order_number, order_id)'
) }}

WITH cleaned AS (
    SELECT
        toUInt64OrNull(toString(order_id))                  AS order_id,
        toUInt64OrNull(toString(user_id))                   AS user_id,
        lower(trim(eval_set))                               AS eval_set,
        toUInt32OrNull(toString(order_number))              AS order_number,
        toUInt8OrNull(toString(order_dow))                  AS order_dow,
        toUInt8OrNull(toString(order_hour_of_day))          AS order_hour_of_day,
        toFloat32OrNull(toString(days_since_prior_order))   AS days_since_prior_order
    FROM {{ source('bronze', 'orders') }}
)

SELECT DISTINCT
    assumeNotNull(order_id)          AS order_id,
    assumeNotNull(user_id)           AS user_id,
    assumeNotNull(eval_set)          AS eval_set,
    assumeNotNull(order_number)      AS order_number,
    assumeNotNull(order_dow)         AS order_dow,
    assumeNotNull(order_hour_of_day) AS order_hour_of_day,
    if(days_since_prior_order >= 0, days_since_prior_order, NULL) AS days_since_prior_order
FROM cleaned
WHERE
    order_id IS NOT NULL
    AND user_id IS NOT NULL
    AND eval_set IS NOT NULL
    AND eval_set != ''
    AND order_number IS NOT NULL
    AND order_number >= 1
    AND order_dow BETWEEN 0 AND 6
    AND order_hour_of_day BETWEEN 0 AND 23