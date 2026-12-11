SELECT
    region.region_name,
    daily.date_day,
    sum(daily.consumption_mwh) AS consumption_mwh
FROM analytics_marts.mart_region_daily AS daily
JOIN analytics_marts.dim_region AS region
    ON daily.region_code = region.region_code
WHERE daily.is_complete_day
GROUP BY region.region_name, daily.date_day
ORDER BY daily.date_day, region.region_name
