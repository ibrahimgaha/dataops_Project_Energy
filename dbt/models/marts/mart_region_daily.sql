select
    f.region_code || '_' || strftime(f.date_day, '%Y%m%d') as region_day_id,
    f.region_code,
    f.date_day,
    sum(f.consumption_mwh) as consumption_mwh,
    sum(f.thermal_mwh) as thermal_mwh,
    sum(f.nuclear_mwh) as nuclear_mwh,
    sum(f.wind_mwh) as wind_mwh,
    sum(f.solar_mwh) as solar_mwh,
    sum(f.hydro_mwh) as hydro_mwh,
    sum(f.bioenergy_mwh) as bioenergy_mwh,
    sum(f.production_mwh) as production_mwh,
    sum(f.renewable_mwh) as renewable_mwh,
    100.0 * sum(f.renewable_mwh) / nullif(sum(f.production_mwh), 0) as renewable_share_pct,
    avg(f.temperature_c) as temperature_c,
    count(*) as valid_hours,
    d.expected_hours,
    count(*) = d.expected_hours as is_complete_day,
    count(*) filter (
        where f.energy_status = 'recent' or f.weather_source = 'forecast'
    ) as provisional_hours
from {{ ref('fct_energy_weather_hourly') }} f
join {{ ref('dim_date') }} d on f.date_day = d.date_day
group by f.region_code, f.date_day, d.expected_hours
