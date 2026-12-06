{#- Referential check scoped to one delivery: rows whose value is not in the target table
    of the same delivery. Blank values are left to the not_null tests. -#}
{% test exists_in_same_delivery(model, column_name, to) %}

select *
from {{ model }}
anti join {{ to }} using (merchant_id, delivery_id, {{ column_name }})
where {{ column_name }} is not null

{% endtest %}
