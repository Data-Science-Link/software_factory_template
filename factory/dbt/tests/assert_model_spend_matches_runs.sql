with mart as (
    select coalesce(sum(spend_usd), 0) as spend_usd, coalesce(sum(runs), 0) as runs
    from {{ ref('mart_model_spend') }}
    where model_grain = 'model'
),
eff as (
    select coalesce(sum(run_count), 0) as runs
    from {{ ref('mart_model_spend') }}
    where model_grain = 'efficiency'
),
fact as (
    select coalesce(sum(actual_cost_usd), 0) as spend_usd, count(*) as runs
    from {{ ref('fct_agent_runs') }}
)
select 'model_spend' as check_name, m.spend_usd as mart, f.spend_usd as fact
from mart m, fact f
where abs(m.spend_usd - f.spend_usd) > 1e-6
union all
select 'model_runs', m.runs, f.runs
from mart m, fact f
where m.runs <> f.runs
union all
select 'efficiency_runs', e.runs, f.runs
from eff e, fact f
where e.runs <> f.runs