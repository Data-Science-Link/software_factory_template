with by_issue as (
    select
        issue,
        count(*) as runs,
        sum(actual_cost_usd) as spend_usd,
        {{ var('issue_cap_usd') }} - sum(actual_cost_usd) as cap_headroom_usd,
        sum(predicted_cost_usd) as predicted_usd,
        sum(actual_cost_usd) - sum(predicted_cost_usd) as variance_usd,
        arg_max(outcome, started_at_utc) as last_outcome,
        max(started_at_utc) as last_run_at_utc
    from {{ ref('fct_agent_runs') }}
    group by issue
),

issue_rows as (
    select
        'issue' as work_grain,
        cast(issue as varchar) as work_key,
        issue,
        cast(null as integer) as pr,
        cast(null as varchar) as work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        runs,
        spend_usd,
        cap_headroom_usd,
        predicted_usd,
        variance_usd,
        last_outcome,
        last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        cast(null as double) as low_usd,
        cast(null as double) as high_usd,
        cast(null as varchar) as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from by_issue
),

pr_rows as (
    select
        'pr' as work_grain,
        concat_ws('::', cast(pr as varchar), cast(issue as varchar)) as work_key,
        issue,
        pr,
        cast(null as varchar) as work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        count(*) as runs,
        sum(actual_cost_usd) as spend_usd,
        cast(null as double) as cap_headroom_usd,
        sum(predicted_cost_usd) as predicted_usd,
        cast(null as double) as variance_usd,
        arg_max(outcome, started_at_utc) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        min(started_at_utc) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        cast(null as double) as low_usd,
        cast(null as double) as high_usd,
        cast(null as varchar) as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from {{ ref('fct_agent_runs') }}
    where pr is not null
    group by pr, issue
),

normalized as (
    select
        coalesce(nullif(lower(trim(work_type)), ''), 'unknown') as work_type,
        gate_passed,
        actual_cost_usd,
        tokens_in,
        tokens_cached,
        tokens_out,
        actions_minutes
    from {{ ref('fct_agent_runs') }}
),

grouped_wt as (
    select
        work_type,
        count(*) as run_count,
        sum(case when gate_passed then 1 else 0 end) as pass_count,
        round(avg(case when gate_passed then 100.0 else 0.0 end), 6) as pass_rate_pct,
        sum(actual_cost_usd) as total_actual_cost_usd,
        avg(actual_cost_usd) as avg_cost_usd,
        sum(coalesce(tokens_in, 0)) as total_tokens_in,
        sum(coalesce(tokens_cached, 0)) as total_tokens_cached,
        sum(coalesce(tokens_out, 0)) as total_tokens_out,
        sum(coalesce(actions_minutes, 0)) as total_actions_minutes
    from normalized
    group by work_type
),

wt_totals as (
    select coalesce(sum(total_actual_cost_usd), 0) as spend_total from grouped_wt
),

work_type_rows as (
    select
        'work_type' as work_grain,
        g.work_type as work_key,
        cast(null as integer) as issue,
        cast(null as integer) as pr,
        g.work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        g.run_count as runs,
        cast(null as double) as spend_usd,
        cast(null as double) as cap_headroom_usd,
        cast(null as double) as predicted_usd,
        cast(null as double) as variance_usd,
        cast(null as varchar) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        g.pass_count,
        g.pass_rate_pct,
        g.total_actual_cost_usd,
        g.avg_cost_usd,
        round(
            case when t.spend_total > 0 then g.total_actual_cost_usd / t.spend_total * 100 else 0 end,
            6
        ) as cost_share_pct,
        g.total_tokens_in,
        g.total_tokens_cached,
        g.total_tokens_out,
        g.total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        cast(null as double) as low_usd,
        cast(null as double) as high_usd,
        cast(null as varchar) as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from grouped_wt g
    cross join wt_totals t
),

measured as (
    select *
    from {{ ref('fct_agent_runs') }}
    where cost_method <> 'not_measured'
),

forecast_issue as (
    select
        'issue' as grain,
        cast(issue as varchar) as grain_key,
        count(*) as runs,
        sum(predicted_cost_usd) as predicted_usd,
        sum(actual_cost_usd) as actual_usd,
        median(tokens_in) as median_tokens_in,
        median(tokens_cached) as median_tokens_cached,
        median(tokens_out) as median_tokens_out
    from measured
    group by issue
),

forecast_complexity as (
    select
        'complexity' as grain,
        complexity as grain_key,
        count(*) as runs,
        sum(predicted_cost_usd) as predicted_usd,
        sum(actual_cost_usd) as actual_usd,
        median(tokens_in) as median_tokens_in,
        median(tokens_cached) as median_tokens_cached,
        median(tokens_out) as median_tokens_out
    from measured
    group by complexity
),

forecast_combined as (
    select * from forecast_issue
    union all
    select * from forecast_complexity
),

forecast_rows as (
    select
        'forecast' as work_grain,
        concat_ws('::', grain, grain_key) as work_key,
        cast(null as integer) as issue,
        cast(null as integer) as pr,
        cast(null as varchar) as work_type,
        grain,
        grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        runs,
        cast(null as double) as spend_usd,
        cast(null as double) as cap_headroom_usd,
        cast(null as double) as predicted_usd,
        cast(null as double) as variance_usd,
        cast(null as varchar) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        predicted_usd as predicted_usd_fva,
        actual_usd,
        median_tokens_in,
        median_tokens_cached,
        median_tokens_out,
        case
            when predicted_usd > 0 then (actual_usd - predicted_usd) / predicted_usd * 100
            else null
        end as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        cast(null as double) as low_usd,
        cast(null as double) as high_usd,
        cast(null as varchar) as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from forecast_combined
),

per_issue_compliance as (
    select
        issue,
        count(*) as runs,
        sum(actual_cost_usd) as spend_usd,
        sum(actual_cost_usd) <= {{ var('issue_target_usd') }} as under_target,
        sum(actual_cost_usd) <= {{ var('issue_cap_usd') }} as under_cap
    from {{ ref('fct_agent_runs') }}
    group by issue
),

compliance_summary as (
    select
        cast(null as integer) as issue,
        count(*) as runs,
        coalesce(sum(spend_usd), 0) as spend_usd,
        coalesce(bool_and(under_target), true) as under_target,
        coalesce(bool_and(under_cap), true) as under_cap
    from per_issue_compliance
),

compliance_combined as (
    select issue, runs, spend_usd, under_target, under_cap from per_issue_compliance
    union all
    select issue, runs, spend_usd, under_target, under_cap from compliance_summary
),

compliance_rows as (
    select
        'compliance' as work_grain,
        coalesce(cast(issue as varchar), 'summary') as work_key,
        issue,
        cast(null as integer) as pr,
        cast(null as varchar) as work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        runs,
        spend_usd,
        cast(null as double) as cap_headroom_usd,
        cast(null as double) as predicted_usd,
        cast(null as double) as variance_usd,
        cast(null as varchar) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        {{ var('issue_target_usd') }} as issue_target_usd,
        {{ var('issue_cap_usd') }} as issue_cap_usd,
        under_target,
        under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        cast(null as double) as low_usd,
        cast(null as double) as high_usd,
        cast(null as varchar) as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from compliance_combined
),

history as (
    select median(spend_usd) as median_spend, count(*) as issue_count
    from by_issue
    where issue is not null
),

forecast_errors as (
    select median(abs(error_pct)) / 100.0 as abs_frac
    from forecast_rows
    where grain = 'issue'
      and error_pct is not null
),

plan_params as (
    select
        {{ var('issue_cap_usd') }} as issue_cap,
        {{ var('issue_target_usd') }} as issue_target,
        (select median_spend from history) as median_spend,
        coalesce((select issue_count from history), 0) as history_n,
        (select abs_frac from forecast_errors) as abs_frac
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
                and p.predicted_cost_usd <= plan_params.issue_cap
                then p.predicted_cost_usd
            when plan_params.median_spend is not null then plan_params.median_spend
            else plan_params.issue_target
        end as raw_estimate,
        case
            when p.predicted_basis = 'approved spec'
                and p.predicted_cost_usd is not null
                and p.predicted_cost_usd >= 0
                and p.predicted_cost_usd <= plan_params.issue_cap
                then 'approved spec'
            when plan_params.median_spend is not null then 'history median'
            else 'target default'
        end as predicted_basis,
        plan_params.issue_cap,
        plan_params.history_n,
        plan_params.abs_frac
    from {{ ref('planned_work') }} p
    cross join plan_params
    where coalesce(p.status, '') <> 'epic'
),

planned_clamped as (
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
),

planned_rows as (
    select
        'planned' as work_grain,
        cast(issue as varchar) as work_key,
        issue,
        cast(null as integer) as pr,
        cast(null as varchar) as work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        title,
        priority,
        risk,
        is_selected,
        cast(null as integer) as runs,
        cast(null as double) as spend_usd,
        cast(null as double) as cap_headroom_usd,
        cast(null as double) as predicted_usd,
        cast(null as double) as variance_usd,
        cast(null as varchar) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        estimate_usd,
        predicted_basis,
        case
            when history_n >= 5 and abs_frac is not null then greatest(0, estimate_usd * (1 - abs_frac))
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
        end as range_note,
        cast(null as bigint) as planned_count,
        cast(null as double) as forecast_usd,
        cast(null as double) as month_budget_remaining,
        cast(null as double) as week_budget_remaining,
        cast(null as varchar) as verdict
    from planned_clamped
),

selected_planned as (
    select * from planned_rows where coalesce(is_selected, false)
),

forecast_totals as (
    select
        count(*) as planned_count,
        coalesce(sum(estimate_usd), 0) as forecast_usd,
        coalesce(sum(low_usd), 0) as low_usd,
        coalesce(sum(high_usd), 0) as high_usd
    from selected_planned
),

run_rate_row as (
    select
        mtd_variable_usd,
        trailing_7d_usd_per_day,
        deepinfra_budget_usd
    from {{ ref('mart_period_spend') }}
    where period_grain = 'run_rate'
    limit 1
),

forecast_summary_row as (
    select
        'forecast_summary' as work_grain,
        'snapshot' as work_key,
        cast(null as integer) as issue,
        cast(null as integer) as pr,
        cast(null as varchar) as work_type,
        cast(null as varchar) as grain,
        cast(null as varchar) as grain_key,
        cast(null as varchar) as title,
        cast(null as varchar) as priority,
        cast(null as varchar) as risk,
        cast(null as boolean) as is_selected,
        cast(null as integer) as runs,
        cast(null as double) as spend_usd,
        cast(null as double) as cap_headroom_usd,
        cast(null as double) as predicted_usd,
        cast(null as double) as variance_usd,
        cast(null as varchar) as last_outcome,
        cast(null as timestamp) as last_run_at_utc,
        cast(null as double) as issue_target_usd,
        cast(null as double) as issue_cap_usd,
        cast(null as boolean) as under_target,
        cast(null as boolean) as under_cap,
        cast(null as integer) as pass_count,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as total_actual_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as cost_share_pct,
        cast(null as bigint) as total_tokens_in,
        cast(null as bigint) as total_tokens_cached,
        cast(null as bigint) as total_tokens_out,
        cast(null as bigint) as total_actions_minutes,
        cast(null as double) as predicted_usd_fva,
        cast(null as double) as actual_usd,
        cast(null as double) as median_tokens_in,
        cast(null as double) as median_tokens_cached,
        cast(null as double) as median_tokens_out,
        cast(null as double) as error_pct,
        cast(null as timestamp) as first_run_at_utc,
        cast(null as double) as estimate_usd,
        cast(null as varchar) as predicted_basis,
        totals.low_usd,
        totals.high_usd,
        cast(null as varchar) as range_note,
        totals.planned_count,
        totals.forecast_usd,
        rate.deepinfra_budget_usd - rate.mtd_variable_usd as month_budget_remaining,
        {{ var('weekly_budget_usd') }} - rate.trailing_7d_usd_per_day * 7 as week_budget_remaining,
        case
            when rate.deepinfra_budget_usd <= 0 then 'no budget set'
            when totals.forecast_usd <= rate.deepinfra_budget_usd - rate.mtd_variable_usd
                then 'Planned work fits the monthly budget'
            else 'Planned work would exceed it by '
                || cast(round(totals.forecast_usd - (rate.deepinfra_budget_usd - rate.mtd_variable_usd), 4) as varchar)
        end as verdict
    from forecast_totals totals
    cross join run_rate_row rate
)

select * from issue_rows
union all select * from pr_rows
union all select * from work_type_rows
union all select * from forecast_rows
union all select * from compliance_rows
union all select * from planned_rows
union all select * from forecast_summary_row