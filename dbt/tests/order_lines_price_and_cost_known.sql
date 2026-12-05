-- A line keeps the price of the time it was ordered, so any snapshot up to its delivery counts.
-- Lines of articles without such a snapshot are skipped.
{{ config(severity='warn') }}

with line_history as (
    select
        lines.delivery_id,
        lines.order_id,
        lines.line_no,
        lines.sku,
        lines.unit_price_net,
        lines.unit_cost_net,
        bool_or(articles.list_price_net = lines.unit_price_net) as price_seen,
        bool_or(articles.purchase_price_net = lines.unit_cost_net) as cost_seen
    from {{ source('staging', 'order_lines') }} as lines
    inner join {{ source('staging', 'articles') }} as articles
        on lines.sku = articles.sku and articles.sequence <= lines.sequence
    group by all
)

select *
from line_history
where price_seen is not true or cost_seen is not true
