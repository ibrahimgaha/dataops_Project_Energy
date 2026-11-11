with ticks as (
    -- Both staging models expose the same named columns and units.
    select * from {{ ref('stg_energy_history') }}
    union all
    select * from {{ ref('stg_energy_recent') }}
),
checked_ticks as (
    select *,
        validation_error is null
        and consumption_mw >= 0
        and isfinite(consumption_mw)
        and isfinite(thermal_mw)
        and isfinite(nuclear_mw)
        and isfinite(wind_mw)
        and isfinite(solar_mw)
        and isfinite(hydro_mw)
        and isfinite(bioenergy_mw)
        and energy_priority > 0
        and date_trunc('minute', timestamp_utc) = timestamp_utc
        and extract(minute from timestamp_utc)::integer % interval_minutes = 0 as is_valid
    from ticks
),
half_hours as (
    select
        region_code,
        time_bucket(interval '30 minutes', timestamp_utc) as half_hour_utc,
        energy_priority,
        energy_status,
        -- MW multiplied by interval duration gives approximate MWh.
        sum(consumption_mw * interval_minutes / 60.0) as consumption_mwh,
        sum(thermal_mw * interval_minutes / 60.0) as thermal_mwh,
        sum(nuclear_mw * interval_minutes / 60.0) as nuclear_mwh,
        sum(wind_mw * interval_minutes / 60.0) as wind_mwh,
        sum(solar_mw * interval_minutes / 60.0) as solar_mwh,
        sum(hydro_mw * interval_minutes / 60.0) as hydro_mwh,
        sum(bioenergy_mw * interval_minutes / 60.0) as bioenergy_mwh,
        count(*) = 30 / interval_minutes
            and count(*) filter (where is_valid) = count(*) as is_complete,
        max(loaded_at) as loaded_at
    from checked_ticks
    group by region_code, half_hour_utc, energy_priority, energy_status, interval_minutes
),
ranked as (
    select *,
        row_number() over (
            partition by region_code, half_hour_utc
            order by energy_priority desc, loaded_at desc
        ) as preference
    from half_hours
)
select
    region_code || '_' || strftime(date_trunc('hour', half_hour_utc), '%Y%m%d%H') as energy_hour_id,
    region_code,
    date_trunc('hour', half_hour_utc) as hour_utc,
    sum(consumption_mwh) as consumption_mwh,
    sum(thermal_mwh) as thermal_mwh,
    sum(nuclear_mwh) as nuclear_mwh,
    sum(wind_mwh) as wind_mwh,
    sum(solar_mwh) as solar_mwh,
    sum(hydro_mwh) as hydro_mwh,
    sum(bioenergy_mwh) as bioenergy_mwh,
    count(*) = 2 and bool_and(is_complete) as is_complete,
    case min(energy_priority)
        when 3 then 'definitive'
        when 2 then 'consolidated'
        when 1 then 'recent'
        else 'unknown'
    end as energy_status,
    max(loaded_at) as loaded_at
from ranked
where preference = 1
group by region_code, hour_utc
