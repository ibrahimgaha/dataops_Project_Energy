{{
    config(
        materialized='incremental',
        unique_key='fact_id',
        incremental_strategy='delete+insert',
        post_hook="delete from {{ this }} where is_complete is not true
            or temperature_c is null or not isfinite(temperature_c)
            or production_mwh < 0 or renewable_mwh < 0 or renewable_mwh > production_mwh"
    )
}}

with joined as (
    select
        e.energy_hour_id as fact_id,
        e.region_code,
        e.hour_utc,
        timezone('Europe/Paris', timezone('UTC', e.hour_utc)) as hour_local,
        e.consumption_mwh,
        e.thermal_mwh, e.nuclear_mwh, e.wind_mwh,
        e.solar_mwh, e.hydro_mwh, e.bioenergy_mwh,
        e.thermal_mwh + e.nuclear_mwh + e.wind_mwh
            + e.solar_mwh + e.hydro_mwh + e.bioenergy_mwh as production_mwh,
        e.wind_mwh + e.solar_mwh + e.hydro_mwh + e.bioenergy_mwh as renewable_mwh,
        w.temperature_c,
        e.energy_status,
        w.weather_source,
        e.is_complete and w.validation_error is null as is_complete,
        greatest(e.loaded_at, w.loaded_at) as source_loaded_at
    from {{ ref('int_energy_hourly') }} e
    left join {{ ref('stg_weather') }} w
        on e.region_code = w.region_code and e.hour_utc = w.hour_utc
    {% if is_incremental() %}
    -- A recently loaded correction may refer to an old observation date.
    where e.loaded_at >= (select coalesce(max(built_at), '1970-01-01'::timestamptz) from {{ this }})
       or w.loaded_at >= (select coalesce(max(built_at), '1970-01-01'::timestamptz) from {{ this }})
    {% endif %}
)
select *,
    hour_local::date as date_day,
    100.0 * renewable_mwh / nullif(production_mwh, 0) as renewable_share_pct,
    current_timestamp as built_at
from joined
-- Invalid changed hours enter the merge and are then deleted by the hook.
-- This also removes a previously valid fact when a correction invalidates it.
