with planned as (
    select *
    from {{ ref('fct_planned_work_forecast') }}
    where coalesce(is_selected, false)
),

totals as (
    select
        count(*) as planned_count,
        coalesce(sum(estimate_usd), 0) as forecast_usd,
        coalesce(sum(low_usd), 0) as low_usd,
        coalesce(sum(high_usd), 0) as high_usd
    from planned
),

rate as (
    select
        mtd_variable_usd,
        trailing_7d_usd_per_day,
        deepinfra_budget_usd
    from {{ ref('rpt_run_rate') }}
)

select
    totals.planned_count,
    totals.forecast_usd,
    totals.low_usd,
    totals.high_usd,
    rate.deepinfra_budget_usd - rate.mtd_variable_usd as month_budget_remaining,
    {{ var('weekly_budget_usd') }} - rate.trailing_7d_usd_per_day * 7 as week_budget_remaining,
    case
        when rate.deepinfra_budget_usd <= 0 then 'no budget set'
        when totals.forecast_usd <= rate.deepinfra_budget_usd - rate.mtd_variable_usd
            then 'Planned work fits the monthly budget'
        else 'Planned work would exceed it by '
            || cast(round(totals.forecast_usd - (rate.deepinfra_budget_usd - rate.mtd_variable_usd), 4) as varchar)
    end as verdict
from totals
cross join rate
