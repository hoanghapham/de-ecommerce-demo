-- Model: article_performance
-- Purpose: quantity sold, net revenue and net margin per article, for one merchant.
--
-- Input: resolved_order_lines
--
-- Grain: one row per sku sold in at least one counted order.
--
-- Columns:
--   merchant_id
--   sku
--   is_known_article   false if a sold line's article is missing from its delivery
--   quantity_sold      sum of qty
--   net_revenue        sum of line_revenue_net
--   net_margin         sum of line_margin_net
--
-- Rules:
--   - A counted order is one whose latest status is 'open', 'paid' or 'shipped'.
--   - No join to articles. Lines with an unknown article are included and flagged.
--   - Order the output by sku.

select
    merchant_id,
    sku,
    bool_and(is_known_article) as is_known_article,
    sum(qty)::bigint as quantity_sold,
    sum(line_revenue_net) as net_revenue,
    sum(line_margin_net) as net_margin
from {{ ref('resolved_order_lines') }}
where status in ('open', 'paid', 'shipped')
group by merchant_id, sku
order by sku
