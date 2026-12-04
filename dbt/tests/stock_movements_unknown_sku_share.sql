-- Returns the unknown movements only when they exceed the share allowed over all accepted movements
with unknown_movements as (
    select delivery_id, movement_id, sku
    from {{ source('staging', 'stock_movements') }}
    anti join {{ source('staging', 'articles') }} using (delivery_id, sku)
)

select *
from unknown_movements
where
    (select count(*) from unknown_movements)
    > {{ var('unknown_sku_error_share') }} * (select count(*) from {{ source('staging', 'stock_movements') }})
