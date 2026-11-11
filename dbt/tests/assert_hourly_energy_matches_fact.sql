-- Trusted facts must keep the energy amount calculated from source intervals.
select f.fact_id
from {{ ref('fct_energy_weather_hourly') }} f
join {{ ref('int_energy_hourly') }} e
    on f.region_code = e.region_code and f.hour_utc = e.hour_utc
where abs(f.consumption_mwh - e.consumption_mwh) > 0.000001
   or not e.is_complete
