-- Returns the unknown lines only when they exceed the share allowed over all resolved lines
with unknown_lines as (
    select merchant_id, delivery_id, order_id, line_no, sku
    from {{ ref('resolved_order_lines') }}
    where not is_known_article
)

select *
from unknown_lines
where
    (select count(*) from unknown_lines)
    > {{ var('unknown_sku_error_share') }} * (select count(*) from {{ ref('resolved_order_lines') }})
