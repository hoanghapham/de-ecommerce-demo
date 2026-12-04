-- Model: stock_on_hand
-- Purpose: stock position per article resulting from all accepted movements, for one merchant.
--
-- Inputs: loaded accepted table stock_movements
--
-- No resolution needed: the input checks guarantee one row per movement_id over all
-- accepted deliveries.
--
-- Grain: one row per sku that has at least one accepted movement.
--
-- Columns:
--   merchant_id
--   sku
--   qty_on_hand    sum of qty_delta
--
-- Rules:
--   - Sum every movement, whatever its reason: sales are negative, goods receipts
--     and cancellations positive.
--   - Do not derive stock from order lines or order status.
--   - There is no opening balance, so qty_on_hand may be negative.
--   - Order the output by sku.

select
    merchant_id,
    sku,
    sum(qty_delta::integer)::bigint as qty_on_hand
from {{ source('staging', 'stock_movements') }}
group by merchant_id, sku
order by sku
