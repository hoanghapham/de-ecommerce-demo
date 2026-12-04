{#- Values that do not parse as the data type. Blank values are left to the not_null tests.
    Numbers must also match a pattern, because a cast alone would silently round them. -#}
{% test parses_as(model, column_name, data_type) %}

{% set patterns = {
    'integer': '-?[0-9]+',
    'decimal(10, 2)': '-?[0-9]+([.][0-9]{1,2})?',
} %}

select *
from {{ model }}
where {{ column_name }} is not null
  and (
    try_cast({{ column_name }} as {{ data_type }}) is null
    {% if data_type in patterns %}
    or not regexp_full_match({{ column_name }}, '{{ patterns[data_type] }}')
    {% endif %}
  )

{% endtest %}
