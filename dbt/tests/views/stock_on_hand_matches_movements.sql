-- Per sku, stock_on_hand is the sum over the distinct accepted movements, with no sku missing or extra
{{ config(meta={'dagster': {'ref': {'name': 'stock_on_hand'}}}) }}

with movements as (
    select
        merchant_id,
        movement_id,
        any_value(sku) as sku,
        any_value(qty_delta::integer) as qty_delta
    from {{ source('staging', 'stock_movements') }}
    group by merchant_id, movement_id
),

expected as (
    select merchant_id, sku, sum(qty_delta) as expected_qty
    from movements
    group by all
)

select merchant_id, sku, qty_on_hand, expected_qty
from {{ ref('stock_on_hand') }}
full join expected using (merchant_id, sku)
where qty_on_hand is distinct from expected_qty
