-- Model: daily_revenue
-- Purpose: orders, net revenue and net margin per day, for one merchant.
--
-- Input: resolved_order_lines
--
-- Grain: one row per order_date.
--
-- Columns:
--   merchant_id
--   order_date
--   order_count   number of distinct counted orders
--   net_revenue   sum of line_revenue_net
--   net_margin    sum of line_margin_net
--
-- Rules:
--   - A counted order is one whose latest status is 'open', 'paid' or 'shipped'.
--     'cancelled' orders contribute nothing.
--   - Revenue is booked on order_date, not on the date of the status change.
--   - Lines with an unknown article are included.
--   - A day without counted orders has no row.
--   - Order the output by order_date.

select
    merchant_id,
    order_date,
    count(distinct order_id) as order_count,
    sum(line_revenue_net) as net_revenue,
    sum(line_margin_net) as net_margin
from {{ ref('resolved_order_lines') }}
where status in ('open', 'paid', 'shipped')
group by merchant_id, order_date
order by order_date
