
{{
    config(
        materialized='incremental',
        unique_key='product_id',
        incremental_strategy='delete+insert',
        engine='MergeTree',
        order_by='product_key'
    )
}}

SELECT

    o.product_id as product_key,
    o.product_name,
    d.department,
    ais.aisle

FROM {{ ref('products') }} AS o

LEFT JOIN {{ ref('aisle') }} AS ais
    ON o.aisle_id = ais.aisle_id

LEFT JOIN {{ ref('departments') }} AS d
    ON o.department_id = d.department_id

{% if is_incremental() %}

WHERE o.product_id IN (
    SELECT product_id
    FROM {{ ref('products') }}
)

{% endif %}
