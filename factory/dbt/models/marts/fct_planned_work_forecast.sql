with history as (
    select
        median(spend_usd) as median_spend,
        count(*) as issue_count
    from {{ ref('agg_spend_by_issue') }}
    where issue is not null
),

errors as (
    select median(abs(error_pct)) / 100.0 as abs_frac
    from {{ ref('fct_forecast_vs_actual') }}
    where grain = 'issue'
      and error_pct is not null
),

params as (
    select
        {{ var('issue_cap_usd') }} as issue_cap,
        {{ var('issue_target_usd') }} as issue_target,
        (select median_spend from history) as median_spend,
        coalesce((select issue_count from history), 0) as history_n,
        (select abs_frac from errors) as abs_frac
),

priced as (
    select
        p.issue,
        p.title,
        p.priority,
        p.risk,
        coalesce(p.is_selected, false) as is_selected,
        case
            when p.predicted_basis = 'approved spec'
                and p.predicted_cost_usd is not null
                and p.predicted_cost_usd >= 0
                and p.predicted_cost_usd <= params.issue_cap
                then p.predicted_cost_usd
            when params.median_spend is not null then params.median_spend
            else params.issue_target
        end as raw_estimate,
        case
            when p.predicted_basis = 'approved spec'
                and p.predicted_cost_usd is not null
                and p.predicted_cost_usd >= 0
                and p.predicted_cost_usd <= params.issue_cap
                then 'approved spec'
            when params.median_spend is not null then 'history median'
            else 'target default'
        end as predicted_basis,
        params.issue_cap,
        params.history_n,
        params.abs_frac
    from {{ ref('planned_work') }} p
    cross join params
    where coalesce(p.status, '') <> 'epic'
),

clamped as (
    select
        issue,
        title,
        priority,
        risk,
        is_selected,
        least(issue_cap, greatest(0, raw_estimate)) as estimate_usd,
        predicted_basis,
        history_n,
        abs_frac,
        issue_cap
    from priced
)

select
    issue,
    title,
    priority,
    risk,
    is_selected,
    estimate_usd,
    predicted_basis,
    case
        when history_n >= 5 and abs_frac is not null
            then greatest(0, estimate_usd * (1 - abs_frac))
        else estimate_usd
    end as low_usd,
    case
        when history_n >= 5 and abs_frac is not null
            then least(issue_cap, greatest(estimate_usd, estimate_usd * (1 + abs_frac)))
        else estimate_usd
    end as high_usd,
    case
        when history_n >= 5 and abs_frac is not null then 'range'
        else 'not enough history'
    end as range_note
from clamped
