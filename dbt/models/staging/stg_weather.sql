with ranked as (
    select
        code_insee_region as region_code,
        timezone('UTC', hour_utc) as hour_utc,
        try_cast(temperature_2m as double) as temperature_c,
        weather_source,
        proxy_city,
        latitude,
        longitude,
        greatest(loaded_at, validated_at) as loaded_at,
        case when validated_at is null then 'Record has not been validated'
            else validation_error end as validation_error,
        row_number() over (
            partition by code_insee_region, hour_utc
            order by
                case weather_source when 'era5' then 2 when 'forecast' then 1 else 0 end desc,
                greatest(loaded_at, validated_at) desc
        ) as preference
    from {{ source('raw', 'weather_hourly') }}
)
select
    region_code || '_' || strftime(hour_utc, '%Y%m%d%H') as weather_hour_id,
    region_code, hour_utc, temperature_c, weather_source,
    proxy_city, latitude, longitude, loaded_at, validation_error
from ranked
where preference = 1
