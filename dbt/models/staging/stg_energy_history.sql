select
    code_insee_region || '_' || strftime(timezone('UTC', date_heure), '%Y%m%d%H%M') as record_id,
    code_insee_region as region_code,
    libelle_region as region_name,
    timezone('UTC', date_heure) as timestamp_utc,
    try_cast(consommation as double) as consumption_mw,
    try_cast(thermique as double) as thermal_mw,
    try_cast(nucleaire as double) as nuclear_mw,
    try_cast(eolien as double) as wind_mw,
    try_cast(solaire as double) as solar_mw,
    try_cast(hydraulique as double) as hydro_mw,
    try_cast(bioenergies as double) as bioenergy_mw,
    30 as interval_minutes,
    case nature
        when 'Données définitives' then 3
        when 'Données consolidées' then 2
        else 0
    end as energy_priority,
    case nature
        when 'Données définitives' then 'definitive'
        when 'Données consolidées' then 'consolidated'
        else 'unknown'
    end as energy_status,
    greatest(loaded_at, validated_at) as loaded_at,
    case when validated_at is null then 'Record has not been validated'
        else validation_error end as validation_error
from {{ source('raw', 'energy_history') }}
