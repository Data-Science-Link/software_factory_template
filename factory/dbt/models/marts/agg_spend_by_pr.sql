select
    pr,
    issue,
    count(*) as runs,
    sum(actual_cost_usd) as spend_usd,
    sum(predicted_cost_usd) as predicted_usd,
    min(started_at_utc) as first_run_at_utc,
    arg_max(outcome, started_at_utc) as last_outcome
from {{ ref('fct_agent_runs') }}
where pr is not null
group by pr, issue
