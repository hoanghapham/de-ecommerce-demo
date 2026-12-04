with required_columns (file_name, column_name) as (
    values
        ('orders.csv', 'order_id'),
        ('orders.csv', 'order_date'),
        ('orders.csv', 'status'),
        ('orders.csv', 'customer_ref'),
        ('orders.csv', 'updated_at'),
        ('order_lines.csv', 'order_id'),
        ('order_lines.csv', 'line_no'),
        ('order_lines.csv', 'sku'),
        ('order_lines.csv', 'qty'),
        ('order_lines.csv', 'unit_price_net'),
        ('order_lines.csv', 'unit_cost_net'),
        ('articles.csv', 'sku'),
        ('articles.csv', 'name'),
        ('articles.csv', 'category'),
        ('articles.csv', 'list_price_net'),
        ('articles.csv', 'purchase_price_net'),
        ('stock_movements.csv', 'movement_id'),
        ('stock_movements.csv', 'sku'),
        ('stock_movements.csv', 'moved_at'),
        ('stock_movements.csv', 'qty_delta'),
        ('stock_movements.csv', 'reason'),
        ('stock_movements.csv', 'order_id')
)

select delivery_id, file_name, column_name
from {{ source('staging', 'expected_row_counts') }}
inner join required_columns using (file_name)
anti join {{ source('staging', 'loaded_columns') }} using (delivery_id, file_name, column_name)
