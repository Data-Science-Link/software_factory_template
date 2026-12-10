select *
from {{ ref('fct_planned_work_forecast') }}
where estimate_usd < 0
   or estimate_usd > {{ var('issue_cap_usd') }} + 1e-9
