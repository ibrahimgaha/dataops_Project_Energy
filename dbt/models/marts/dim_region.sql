with regions as (
    select region_code, region_name from {{ ref('stg_energy_history') }}
    where validation_error is null
    union
    select region_code, region_name from {{ ref('stg_energy_recent') }}
    where validation_error is null
),
locations as (
    select
        region_code,
        min(proxy_city) as proxy_city,
        min(latitude) as latitude,
        min(longitude) as longitude
    from {{ ref('stg_weather') }}
    where validation_error is null
    group by region_code
)
select
    r.region_code,
    min(r.region_name) as region_name,
    l.proxy_city, l.latitude, l.longitude
from regions r
left join locations l on r.region_code = l.region_code
group by r.region_code, l.proxy_city, l.latitude, l.longitude
