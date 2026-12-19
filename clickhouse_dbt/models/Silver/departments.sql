{{ config(
    materialized='table',
    engine='MergeTree()',
    order_by='(department_id)'
) }}

WITH cleaned AS (
    SELECT
        toUInt32OrNull(toString(department_id)) AS department_id,
        trim(department)                        AS department
    FROM {{ source('bronze', 'departments') }}
)

SELECT DISTINCT
    assumeNotNull(department_id) AS department_id,
    assumeNotNull(department)    AS department
FROM cleaned
WHERE
    department_id IS NOT NULL
    AND department IS NOT NULL
    AND department != ''