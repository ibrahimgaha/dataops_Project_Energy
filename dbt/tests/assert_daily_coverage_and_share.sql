-- Partial days are labelled explicitly, and shares use totals of energy.
select region_day_id
from {{ ref('mart_region_daily') }}
where valid_hours > expected_hours
   or is_complete_day <> (valid_hours = expected_hours)
   or renewable_share_pct < 0
   or renewable_share_pct > 100
   or abs(renewable_share_pct - 100.0 * renewable_mwh / nullif(production_mwh, 0)) > 0.000001
