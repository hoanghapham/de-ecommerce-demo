-- Per order and sku, the resolved line quantity equals the quantity of the sale movements
{{ config(severity='warn', meta={'dagster': {'ref': {'name': 'resolved_order_lines'}}}) }}

with ordered as (
    select merchant_id, order_id, sku, sum(qty) as line_qty
    from {{ ref('resolved_order_lines') }}
    group by all
),

sold as (
    select merchant_id, order_id, sku, -sum(qty_delta::integer) as sale_qty
    from {{ source('staging', 'stock_movements') }}
    where reason = 'sale'
    group by all
)

select merchant_id, order_id, sku, line_qty, sale_qty
from ordered
full join sold using (merchant_id, order_id, sku)
where line_qty is distinct from sale_qty
