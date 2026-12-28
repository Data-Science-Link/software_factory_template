with issue_mart as (
    select coalesce(sum(spend_usd), 0) as spend_usd, coalesce(sum(runs), 0) as runs
    from {{ ref('mart_work_spend') }}
    where work_grain = 'issue'
),
issue_fact as (
    select coalesce(sum(actual_cost_usd), 0) as spend_usd, count(*) as runs
    from {{ ref('fct_agent_runs') }}
),
work_type_mart as (
    select coalesce(sum(total_actual_cost_usd), 0) as spend_usd, coalesce(sum(runs), 0) as runs
    from {{ ref('mart_work_spend') }}
    where work_grain = 'work_type'
),
work_type_fact as (
    select coalesce(sum(actual_cost_usd), 0) as spend_usd, count(*) as runs
    from {{ ref('fct_agent_runs') }}
)
select 'issue_spend' as check_name, i.spend_usd as mart, f.spend_usd as fact
from issue_mart i, issue_fact f
where abs(i.spend_usd - f.spend_usd) > 1e-6
union all
select 'issue_runs', i.runs, f.runs
from issue_mart i, issue_fact f
where i.runs <> f.runs
union all
select 'work_type_spend', w.spend_usd, f.spend_usd
from work_type_mart w, work_type_fact f
where abs(w.spend_usd - f.spend_usd) > 1e-6
union all
select 'work_type_runs', w.runs, f.runs
from work_type_mart w, work_type_fact f
where w.runs <> f.runs