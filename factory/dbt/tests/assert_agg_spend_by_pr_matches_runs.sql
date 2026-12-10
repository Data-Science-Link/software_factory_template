with rolled as (
    select coalesce(sum(spend_usd), 0) as spend_usd
    from {{ ref('agg_spend_by_pr') }}
),

facts as (
    select coalesce(sum(actual_cost_usd), 0) as spend_usd
    from {{ ref('fct_agent_runs') }}
    where pr is not null
)

select *
from rolled
cross join facts
where abs(rolled.spend_usd - facts.spend_usd) > 1e-6
