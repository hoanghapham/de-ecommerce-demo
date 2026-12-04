-- Per sku, article_performance has the line quantity of the paid and shipped orders.
-- Independent of the views on purpose: the latest order is resolved again, with arg_max.
{{ config(meta={'dagster': {'ref': {'name': 'article_performance'}}}) }}

with latest_orders as (
    select
        merchant_id,
        order_id,
        arg_max(
            {'delivery_id': delivery_id, 'status': status, 'order_date': order_date::date},
            (updated_at::timestamptz, sequence, delivery_id)
        ) as latest
    from {{ source('staging', 'orders') }}
    group by merchant_id, order_id
),

counted_orders as (
    select merchant_id, order_id, latest.delivery_id as delivery_id, latest.order_date as order_date
    from latest_orders
    where latest.status in ('paid', 'shipped')
),

counted_lines as (
    select
        merchant_id,
        sku,
        qty::integer as qty,
        unit_price_net::decimal(10, 2) as unit_price_net,
        unit_cost_net::decimal(10, 2) as unit_cost_net
    from {{ source('staging', 'order_lines') }}
    semi join counted_orders using (merchant_id, delivery_id, order_id)
),

expected as (
    select merchant_id, sku, sum(qty) as expected_quantity
    from counted_lines
    group by all
)

select merchant_id, sku, quantity_sold, expected_quantity
from {{ ref('article_performance') }}
full join expected using (merchant_id, sku)
where quantity_sold is distinct from expected_quantity
