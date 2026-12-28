select *
from {{ ref('mart_period_spend') }}
where period_grain = 'weekly'
  and budget_used_pct <> round(
      spend_usd / nullif(budget_usd, 0) * 100,
      6
  )