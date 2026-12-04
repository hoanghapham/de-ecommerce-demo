-- Net revenue and margin of both views equal those recomputed from the accepted deliveries.
-- Independent of the views on purpose: the latest order is resolved again, with arg_max.
{{ config(meta={'dagster': {'ref': {'name': 'daily_revenue'}}}) }}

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

recomputed as (
    select
        merchant_id,
        sum(qty * unit_price_net) as expected_revenue,
        sum(qty * (unit_price_net - unit_cost_net)) as expected_margin
    from counted_lines
    group by merchant_id
),

expected as (
    select *
    from recomputed
    cross join (values ('daily_revenue'), ('article_performance')) as views (view_name)
),

actual as (
    select
        'daily_revenue' as view_name,
        merchant_id,
        sum(net_revenue) as net_revenue,
        sum(net_margin) as net_margin
    from {{ ref('daily_revenue') }}
    group by merchant_id
    union all
    select 'article_performance', merchant_id, sum(net_revenue), sum(net_margin)
    from {{ ref('article_performance') }}
    group by merchant_id
)

select view_name, merchant_id, net_revenue, expected_revenue, net_margin, expected_margin
from actual
full join expected using (view_name, merchant_id)
where net_revenue is distinct from expected_revenue or net_margin is distinct from expected_margin
