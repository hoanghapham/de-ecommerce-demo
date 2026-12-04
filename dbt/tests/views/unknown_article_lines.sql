-- Every resolved line of an article that is missing from its delivery
{{ config(severity='warn') }}

select merchant_id, delivery_id, order_id, line_no, sku
from {{ ref('resolved_order_lines') }}
where not is_known_article
