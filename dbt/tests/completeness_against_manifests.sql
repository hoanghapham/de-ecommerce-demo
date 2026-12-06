-- Every admitted delivery has exactly the rows its manifest declares, and nothing else is loaded
with loaded as (
    select delivery_id, 'orders.csv' as file_name, count(*) as row_count
    from {{ source('staging', 'orders') }}
    group by all
    union all
    select delivery_id, 'order_lines.csv', count(*)
    from {{ source('staging', 'order_lines') }}
    group by all
    union all
    select delivery_id, 'articles.csv', count(*)
    from {{ source('staging', 'articles') }}
    group by all
    union all
    select delivery_id, 'stock_movements.csv', count(*)
    from {{ source('staging', 'stock_movements') }}
    group by all
)

select
    delivery_id,
    file_name,
    expected.row_count as expected_rows,
    coalesce(loaded.row_count, 0) as loaded_rows
from {{ source('staging', 'expected_row_counts') }} as expected
full join loaded using (delivery_id, file_name)
where expected.row_count is distinct from coalesce(loaded.row_count, 0)
