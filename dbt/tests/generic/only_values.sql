{#- Like accepted_values, but returns the offending rows, so that their keys can be reported -#}
{% test only_values(model, column_name, values) %}

select *
from {{ model }}
where {{ column_name }} not in ('{{ values | join("', '") }}')

{% endtest %}
