with bounds as (
    select
        min(timezone('Europe/Paris', timezone('UTC', hour_utc))::date) as first_day,
        max(timezone('Europe/Paris', timezone('UTC', hour_utc))::date) as last_day
    from {{ ref('int_energy_hourly') }}
),
days as (
    select generated.day::date as date_day
    from bounds,
        generate_series(first_day, last_day, interval '1 day') as generated(day)
)
select
    date_day,
    extract(year from date_day)::integer as year_number,
    extract(month from date_day)::integer as month_number,
    extract(isodow from date_day)::integer as day_of_week,
    extract(isodow from date_day) in (6, 7) as is_weekend,
    -- French days contain 23 or 25 hours at the two clock changes.
    date_diff(
        'hour',
        timezone('Europe/Paris', date_day::timestamp),
        timezone('Europe/Paris', (date_day + interval '1 day')::timestamp)
    ) as expected_hours
from days
