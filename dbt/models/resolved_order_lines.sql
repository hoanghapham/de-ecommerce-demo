-- Model: resolved_order_lines
-- Purpose: every line of the latest version of each order, whatever its status, for one
--          merchant. Read by daily_revenue, article_performance and the unknown-article
--          exceptions file.
--
-- CTEs (resolution happens here):
--   latest_orders    one row per order_id: newest updated_at, then highest sequence.
--                    Keeps order_date, status and the winning delivery_id
--   latest_lines     the order_lines of each order's winning delivery only
--
-- Grain: one row per order_id and line_no.
--
-- Added columns:
--   is_known_article   false when the sku is missing from the articles snapshot of the
--                      line's own delivery
--   line_revenue_net   qty * unit_price_net
--   line_margin_net    qty * (unit_price_net - unit_cost_net)
--
-- Rules:
--   - Price and cost are those captured on the line, not the current article prices.
--   - Lines with an unknown article are kept and flagged.
--   - Keep money as decimals.

with latest_orders as (
    select merchant_id, order_id, order_date::date as order_date, status, delivery_id
    from {{ source('staging', 'orders') }}
    qualify row_number() over (
        partition by merchant_id, order_id
        order by updated_at::timestamptz desc, sequence desc, delivery_id desc
    ) = 1
),

latest_lines as (
    select
        lines.merchant_id,
        lines.delivery_id,
        lines.order_id,
        lines.line_no::integer as line_no,
        lines.sku,
        lines.qty::integer as qty,
        lines.unit_price_net::decimal(10, 2) as unit_price_net,
        lines.unit_cost_net::decimal(10, 2) as unit_cost_net,
        latest_orders.status,
        latest_orders.order_date
    from {{ source('staging', 'order_lines') }} as lines
    inner join latest_orders using (merchant_id, delivery_id, order_id)
)

select
    *,
    qty * unit_price_net as line_revenue_net,
    qty * (unit_price_net - unit_cost_net) as line_margin_net,
    exists (
        from {{ source('staging', 'articles') }} as articles
        where
            articles.merchant_id = latest_lines.merchant_id
            and articles.delivery_id = latest_lines.delivery_id
            and articles.sku = latest_lines.sku
    ) as is_known_article
from latest_lines
order by order_id, line_no
