select *
from {{ ref('fct_planned_work_forecast') }}
where low_usd > estimate_usd + 1e-9
   or estimate_usd > high_usd + 1e-9
