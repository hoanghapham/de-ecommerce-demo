-- Per order date, and so in total, daily_revenue counts the open, paid and shipped orders.
-- Independent of the views on purpose: the latest order is resolved again, with arg_max.
{{ config(meta={'dagster': {'ref': {'name': 'daily_revenue'}}}) }}

with latest_orders as (
    select
        merchant_id,
        order_id,
        arg_max(
            {'delivery_id': delivery_id, 'status': status, 'order_date': order_date},
            (updated_at, sequence, delivery_id)
        ) as latest
    from {{ source('staging', 'orders') }}
    group by merchant_id, order_id
),

counted_orders as (
    select merchant_id, order_id, latest.delivery_id as delivery_id, latest.order_date as order_date
    from latest_orders
    where latest.status in ('open', 'paid', 'shipped')
),

expected as (
    select merchant_id, order_date, count(*) as expected_count
    from counted_orders
    group by all
)

select merchant_id, order_date, order_count, expected_count
from {{ ref('daily_revenue') }}
full join expected using (merchant_id, order_date)
where order_count is distinct from expected_count
