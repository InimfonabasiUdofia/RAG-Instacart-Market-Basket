{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(department_id)'
) }}

SELECT
distinct
    department_id AS department_id,
    trim(department) AS department

FROM {{ source('bronze', 'departments') }}

WHERE
    department_id IS NOT NULL