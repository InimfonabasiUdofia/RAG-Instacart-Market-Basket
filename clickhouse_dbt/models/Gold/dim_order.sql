
{{
    config(
        materialized='incremental',
        unique_key=['order_key', 'product_id'],
        incremental_strategy='delete+insert',
        engine='MergeTree',
        order_by=['order_key', 'product_key']
    )
}}

SELECT 
    order_id AS order_key,
    product_id AS product_key,
    reordered ,
    add_to_cart_order

FROM {{ ref('order_products') }} 
