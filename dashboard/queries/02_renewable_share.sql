SELECT
    date_day,
    100.0 * sum(renewable_mwh) / nullif(sum(production_mwh), 0) AS renewable_share_pct
FROM analytics_marts.mart_region_daily
WHERE is_complete_day
GROUP BY date_day
ORDER BY date_day
