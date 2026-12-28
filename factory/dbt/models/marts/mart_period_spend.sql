with params as (
    select
        coalesce(
            try_cast(nullif('{{ var("as_of_date") }}', '') as date),
            cast(now() at time zone 'UTC' as date)
        ) as as_of_date
),

daily as (
    select
        'daily' as period_grain,
        cast(run_date as varchar) as period_key,
        cast(run_date as date) as spend_date,
        cast(null as date) as week_start_utc,
        cast(null as date) as week_end_utc,
        cast(null as integer) as iso_year,
        cast(null as integer) as iso_week,
        cast(null as date) as month_start_utc,
        cast(null as date) as month_start,
        count(*) as runs,
        cast(null as integer) as issues,
        cast(null as integer) as distinct_issues,
        sum(actual_cost_usd) as spend_usd,
        cast(null as double) as total_cost_usd,
        sum(tokens_in) as tokens_in,
        sum(tokens_cached) as tokens_cached,
        sum(tokens_out) as tokens_out,
        sum(actions_minutes) as actions_minutes,
        cast(null as double) as budget_usd,
        cast(null as double) as monthly_budget_usd,
        cast(null as double) as budget_used_pct,
        cast(null as boolean) as over_budget,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as avg_cost_per_issue_usd,
        cast(null as date) as as_of_date,
        cast(null as integer) as days_elapsed,
        cast(null as integer) as days_in_month,
        cast(null as double) as mtd_variable_usd,
        cast(null as double) as trailing_7d_usd_per_day,
        cast(null as double) as trailing_30d_usd_per_day,
        cast(null as double) as projected_month_end_variable_usd,
        cast(null as double) as fixed_costs_month_usd,
        cast(null as double) as total_mtd_usd,
        cast(null as double) as projected_month_end_total_usd,
        cast(null as double) as deepinfra_budget_usd,
        cast(null as bigint) as actions_minutes_mtd,
        cast(null as bigint) as actions_minutes_quota,
        cast(null as double) as actions_minutes_used_pct,
        cast(null as integer) as run_count
    from {{ ref('fct_agent_runs') }}
    group by run_date
),

weeks as (
    select
        p.as_of_date,
        unnest(generate_series(
            date_trunc('week', date_trunc('month', p.as_of_date)),
            cast(p.as_of_date as timestamp),
            interval '1' week
        )) as week_start
    from params p
),

week_spend as (
    select
        cast(date_trunc('week', f.run_date) as timestamp) as week_start,
        count(*) as runs,
        count(distinct f.issue) as issues,
        sum(f.actual_cost_usd) as spend_usd
    from {{ ref('fct_agent_runs') }} f
    cross join params p
    where f.run_date between date_trunc('month', p.as_of_date) and p.as_of_date
    group by cast(date_trunc('week', f.run_date) as timestamp)
),

weekly as (
    select
        'weekly' as period_grain,
        cast(cast(w.week_start as date) as varchar) as period_key,
        cast(null as date) as spend_date,
        cast(w.week_start as date) as week_start_utc,
        cast(date_trunc('week', w.week_start) + interval '6' day as date) as week_end_utc,
        cast(extract(isoyear from w.week_start) as integer) as iso_year,
        cast(extract(week from w.week_start) as integer) as iso_week,
        cast(null as date) as month_start_utc,
        cast(null as date) as month_start,
        coalesce(s.runs, 0) as runs,
        coalesce(s.issues, 0) as issues,
        cast(null as integer) as distinct_issues,
        coalesce(s.spend_usd, 0) as spend_usd,
        cast(null as double) as total_cost_usd,
        cast(null as bigint) as tokens_in,
        cast(null as bigint) as tokens_cached,
        cast(null as bigint) as tokens_out,
        cast(null as bigint) as actions_minutes,
        {{ var('weekly_budget_usd') }} as budget_usd,
        cast(null as double) as monthly_budget_usd,
        round(
            coalesce(s.spend_usd, 0) / nullif({{ var('weekly_budget_usd') }}, 0) * 100,
            6
        ) as budget_used_pct,
        coalesce(s.spend_usd, 0) > {{ var('weekly_budget_usd') }} as over_budget,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as avg_cost_per_issue_usd,
        cast(null as date) as as_of_date,
        cast(null as integer) as days_elapsed,
        cast(null as integer) as days_in_month,
        cast(null as double) as mtd_variable_usd,
        cast(null as double) as trailing_7d_usd_per_day,
        cast(null as double) as trailing_30d_usd_per_day,
        cast(null as double) as projected_month_end_variable_usd,
        cast(null as double) as fixed_costs_month_usd,
        cast(null as double) as total_mtd_usd,
        cast(null as double) as projected_month_end_total_usd,
        cast(null as double) as deepinfra_budget_usd,
        cast(null as bigint) as actions_minutes_mtd,
        cast(null as bigint) as actions_minutes_quota,
        cast(null as double) as actions_minutes_used_pct,
        cast(null as integer) as run_count
    from weeks w
    left join week_spend s on s.week_start = w.week_start
),

months as (
    select
        p.as_of_date,
        unnest(generate_series(
            date_trunc('month', p.as_of_date) - interval '2' month,
            date_trunc('month', p.as_of_date),
            interval '1' month
        )) as month_start
    from params p
),

month_spend as (
    select
        cast(date_trunc('month', f.run_date) as timestamp) as month_start,
        count(*) as runs,
        count(distinct f.issue) as issues,
        sum(f.actual_cost_usd) as spend_usd
    from {{ ref('fct_agent_runs') }} f
    cross join params p
    where f.run_date <= p.as_of_date
      and f.run_date >= date_trunc('month', p.as_of_date) - interval '2' month
    group by cast(date_trunc('month', f.run_date) as timestamp)
),

monthly_budget as (
    select
        'monthly' as period_grain,
        cast(cast(m.month_start as date) as varchar) as period_key,
        cast(null as date) as spend_date,
        cast(null as date) as week_start_utc,
        cast(null as date) as week_end_utc,
        cast(null as integer) as iso_year,
        cast(null as integer) as iso_week,
        cast(m.month_start as date) as month_start_utc,
        cast(null as date) as month_start,
        coalesce(s.runs, 0) as runs,
        coalesce(s.issues, 0) as issues,
        cast(null as integer) as distinct_issues,
        coalesce(s.spend_usd, 0) as spend_usd,
        cast(null as double) as total_cost_usd,
        cast(null as bigint) as tokens_in,
        cast(null as bigint) as tokens_cached,
        cast(null as bigint) as tokens_out,
        cast(null as bigint) as actions_minutes,
        {{ var('deepinfra_monthly_budget_usd') }} as budget_usd,
        cast(null as double) as monthly_budget_usd,
        round(
            coalesce(s.spend_usd, 0) / nullif({{ var('deepinfra_monthly_budget_usd') }}, 0) * 100,
            6
        ) as budget_used_pct,
        coalesce(s.spend_usd, 0) > {{ var('deepinfra_monthly_budget_usd') }} as over_budget,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as avg_cost_per_issue_usd,
        cast(null as date) as as_of_date,
        cast(null as integer) as days_elapsed,
        cast(null as integer) as days_in_month,
        cast(null as double) as mtd_variable_usd,
        cast(null as double) as trailing_7d_usd_per_day,
        cast(null as double) as trailing_30d_usd_per_day,
        cast(null as double) as projected_month_end_variable_usd,
        cast(null as double) as fixed_costs_month_usd,
        cast(null as double) as total_mtd_usd,
        cast(null as double) as projected_month_end_total_usd,
        cast(null as double) as deepinfra_budget_usd,
        cast(null as bigint) as actions_minutes_mtd,
        cast(null as bigint) as actions_minutes_quota,
        cast(null as double) as actions_minutes_used_pct,
        cast(null as integer) as run_count
    from months m
    left join month_spend s on s.month_start = m.month_start
),

cfo_stats as (
    select
        cast(date_trunc('month', f.run_date) as timestamp) as month_start,
        count(*) as run_count,
        count(distinct f.issue) as distinct_issues,
        sum(f.actual_cost_usd) as total_cost_usd,
        sum(case when f.gate_passed then 1 else 0 end) as passed_count
    from {{ ref('fct_agent_runs') }} f
    cross join params p
    where f.run_date <= p.as_of_date
      and f.run_date >= date_trunc('month', p.as_of_date) - interval '2' month
    group by cast(date_trunc('month', f.run_date) as timestamp)
),

monthly_cfo as (
    select
        'monthly_cfo' as period_grain,
        cast(cast(m.month_start as date) as varchar) as period_key,
        cast(null as date) as spend_date,
        cast(null as date) as week_start_utc,
        cast(null as date) as week_end_utc,
        cast(null as integer) as iso_year,
        cast(null as integer) as iso_week,
        cast(null as date) as month_start_utc,
        cast(m.month_start as date) as month_start,
        cast(null as integer) as runs,
        cast(null as integer) as issues,
        coalesce(r.distinct_issues, 0) as distinct_issues,
        cast(null as double) as spend_usd,
        coalesce(r.total_cost_usd, 0) as total_cost_usd,
        cast(null as bigint) as tokens_in,
        cast(null as bigint) as tokens_cached,
        cast(null as bigint) as tokens_out,
        cast(null as bigint) as actions_minutes,
        cast(null as double) as budget_usd,
        {{ var('deepinfra_monthly_budget_usd') }} as monthly_budget_usd,
        round(
            coalesce(r.total_cost_usd, 0) / nullif({{ var('deepinfra_monthly_budget_usd') }}, 0) * 100,
            6
        ) as budget_used_pct,
        cast(null as boolean) as over_budget,
        case
            when coalesce(r.run_count, 0) > 0
                then round(coalesce(r.passed_count, 0)::double / r.run_count * 100, 6)
            else null
        end as pass_rate_pct,
        case
            when coalesce(r.distinct_issues, 0) > 0
                then coalesce(r.total_cost_usd, 0) / r.distinct_issues
            else null
        end as avg_cost_per_issue_usd,
        cast(null as date) as as_of_date,
        cast(null as integer) as days_elapsed,
        cast(null as integer) as days_in_month,
        cast(null as double) as mtd_variable_usd,
        cast(null as double) as trailing_7d_usd_per_day,
        cast(null as double) as trailing_30d_usd_per_day,
        cast(null as double) as projected_month_end_variable_usd,
        cast(null as double) as fixed_costs_month_usd,
        cast(null as double) as total_mtd_usd,
        cast(null as double) as projected_month_end_total_usd,
        cast(null as double) as deepinfra_budget_usd,
        cast(null as bigint) as actions_minutes_mtd,
        cast(null as bigint) as actions_minutes_quota,
        cast(null as double) as actions_minutes_used_pct,
        coalesce(r.run_count, 0) as run_count
    from months m
    left join cfo_stats r on r.month_start = m.month_start
),

rates as (
    select
        p.as_of_date,
        cast(date_trunc('month', p.as_of_date) as date) as month_start,
        day(p.as_of_date) as days_elapsed,
        day(last_day(p.as_of_date)) as days_in_month,
        coalesce(sum(f.actual_cost_usd) filter (
            where f.run_date >= date_trunc('month', p.as_of_date)
              and f.run_date <= p.as_of_date
        ), 0) as mtd_variable_usd,
        coalesce(sum(f.actual_cost_usd) filter (
            where f.run_date > p.as_of_date - interval '7' day
              and f.run_date <= p.as_of_date
        ), 0) / 7.0 as trailing_7d_usd_per_day,
        coalesce(sum(f.actual_cost_usd) filter (
            where f.run_date > p.as_of_date - interval '30' day
              and f.run_date <= p.as_of_date
        ), 0) / 30.0 as trailing_30d_usd_per_day,
        coalesce(sum(f.actions_minutes) filter (
            where f.run_date >= date_trunc('month', p.as_of_date)
              and f.run_date <= p.as_of_date
        ), 0) as actions_minutes_mtd
    from params p
    left join {{ ref('fct_agent_runs') }} f on true
    group by
        p.as_of_date,
        cast(date_trunc('month', p.as_of_date) as date),
        day(p.as_of_date),
        day(last_day(p.as_of_date))
),

run_rate as (
    select
        'run_rate' as period_grain,
        'snapshot' as period_key,
        cast(null as date) as spend_date,
        cast(null as date) as week_start_utc,
        cast(null as date) as week_end_utc,
        cast(null as integer) as iso_year,
        cast(null as integer) as iso_week,
        cast(null as date) as month_start_utc,
        cast(null as date) as month_start,
        cast(null as integer) as runs,
        cast(null as integer) as issues,
        cast(null as integer) as distinct_issues,
        cast(null as double) as spend_usd,
        cast(null as double) as total_cost_usd,
        cast(null as bigint) as tokens_in,
        cast(null as bigint) as tokens_cached,
        cast(null as bigint) as tokens_out,
        cast(null as bigint) as actions_minutes,
        cast(null as double) as budget_usd,
        cast(null as double) as monthly_budget_usd,
        mtd_variable_usd / {{ var('deepinfra_monthly_budget_usd') }} * 100 as budget_used_pct,
        cast(null as boolean) as over_budget,
        cast(null as double) as pass_rate_pct,
        cast(null as double) as avg_cost_per_issue_usd,
        as_of_date,
        days_elapsed,
        days_in_month,
        mtd_variable_usd,
        trailing_7d_usd_per_day,
        trailing_30d_usd_per_day,
        mtd_variable_usd / days_elapsed * days_in_month as projected_month_end_variable_usd,
        {{ var('fixed_costs_monthly_usd') }} as fixed_costs_month_usd,
        mtd_variable_usd + {{ var('fixed_costs_monthly_usd') }} as total_mtd_usd,
        mtd_variable_usd / days_elapsed * days_in_month + {{ var('fixed_costs_monthly_usd') }} as projected_month_end_total_usd,
        {{ var('deepinfra_monthly_budget_usd') }} as deepinfra_budget_usd,
        actions_minutes_mtd,
        {{ var('actions_minutes_month') }} as actions_minutes_quota,
        actions_minutes_mtd / {{ var('actions_minutes_month') }} * 100 as actions_minutes_used_pct,
        cast(null as integer) as run_count
    from rates
)

select * from daily
union all select * from weekly
union all select * from monthly_budget
union all select * from monthly_cfo
union all select * from run_rate