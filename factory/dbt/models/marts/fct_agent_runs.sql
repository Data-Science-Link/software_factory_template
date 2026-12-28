with deduped as (
    select
        *,
        row_number() over (partition by run_id order by ended_at desc) as rn
    from {{ ref('agent_runs') }}
),

staging as (
    select
        run_id,
        repo,
        issue,
        pr,
        trigger,
        triggered_by,
        harness,
        provider,
        model,
        lower(trim(model)) as model_id,
        escalated_from,
        complexity,
        risk,
        work_type,
        price_table_version,
        price_in_per_mtok,
        price_cached_per_mtok,
        price_out_per_mtok,
        requests,
        tokens_in,
        tokens_cached,
        tokens_out,
        tokens_reasoning,
        predicted_cost_usd,
        actual_cost_usd,
        cost_method,
        key_spend_delta_usd,
        cost_check,
        budget_cap_usd,
        issue_spend_to_date_usd,
        started_at,
        cast(cast(started_at as timestamptz) at time zone 'UTC' as timestamp) as started_at_utc,
        ended_at,
        cast(cast(ended_at as timestamptz) at time zone 'UTC' as timestamp) as ended_at_utc,
        duration_s,
        actions_minutes,
        runner,
        outcome,
        gate_passed
    from deduped
    where rn = 1
),

fact as (
    select
        *,
        row_number() over (partition by issue order by started_at_utc, run_id) as issue_run_seq
    from staging
)

select
    run_id,
    issue,
    pr,
    harness,
    provider,
    model_id,
    complexity,
    risk,
    work_type,
    cost_method,
    outcome,
    gate_passed,
    started_at_utc,
    ended_at_utc,
    cast(started_at_utc as date) as run_date,
    requests,
    tokens_in,
    tokens_cached,
    tokens_out,
    tokens_reasoning,
    predicted_cost_usd,
    actual_cost_usd,
    actual_cost_usd - predicted_cost_usd as cost_variance_usd,
    case
        when predicted_cost_usd > 0
            then (actual_cost_usd - predicted_cost_usd) / predicted_cost_usd * 100
        else null
    end as cost_variance_pct,
    tokens_cached / nullif(tokens_in, 0) as cache_hit_rate,
    cast(null as boolean) as is_merged,
    issue_run_seq,
    (issue_run_seq = 1 and gate_passed) as first_time_gate_pass,
    duration_s,
    actions_minutes,
    price_table_version,
    price_in_per_mtok,
    price_cached_per_mtok,
    price_out_per_mtok
from fact