SELECT
    region.region_name,
    daily.date_day,
    daily.temperature_c,
    daily.consumption_mwh
FROM analytics_marts.mart_region_daily AS daily
JOIN analytics_marts.dim_region AS region
    ON daily.region_code = region.region_code
WHERE daily.is_complete_day
  AND daily.temperature_c IS NOT NULL
ORDER BY daily.date_day, region.region_name
