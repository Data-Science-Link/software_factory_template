with model_agg as (
    select
        model_id,
        count(*) as runs,
        sum(tokens_in) as tokens_in,
        sum(tokens_cached) as tokens_cached,
        sum(tokens_out) as tokens_out,
        sum(actual_cost_usd) as spend_usd,
        sum(tokens_cached) / nullif(sum(tokens_in), 0) as cache_hit_rate,
        avg(case when gate_passed then 1.0 else 0.0 end) as gate_pass_rate
    from {{ ref('fct_agent_runs') }}
    group by model_id
),

model_rows as (
    select
        'model' as model_grain,
        model_id as model_key,
        model_id,
        cast(null as varchar) as model,
        cast(null as varchar) as harness,
        cast(null as varchar) as provider,
        cast(null as varchar) as efficiency_grain_key,
        runs,
        cast(null as integer) as run_count,
        cast(null as integer) as passed_count,
        cast(null as double) as pass_rate_pct,
        spend_usd,
        cast(null as double) as total_cost_usd,
        cast(null as double) as avg_cost_usd,
        cast(null as double) as median_cost_usd,
        cast(null as double) as cost_per_passed_run_usd,
        tokens_in,
        tokens_cached,
        tokens_out,
        cache_hit_rate,
        gate_pass_rate,
        cast(null as bigint) as total_tokens,
        cast(null as double) as avg_duration_seconds
    from model_agg
),

efficiency as (
    select
        model_id as model,
        harness,
        provider,
        concat_ws('::', model_id, harness, provider) as efficiency_grain_key,
        count(*) as run_count,
        sum(case when gate_passed then 1 else 0 end) as passed_count,
        round(avg(case when gate_passed then 100.0 else 0.0 end), 6) as pass_rate_pct,
        sum(actual_cost_usd) as total_cost_usd,
        avg(actual_cost_usd) as avg_cost_usd,
        median(actual_cost_usd) as median_cost_usd,
        case
            when sum(case when gate_passed then 1 else 0 end) > 0
                then sum(actual_cost_usd) / sum(case when gate_passed then 1 else 0 end)
            else null
        end as cost_per_passed_run_usd,
        sum(
            coalesce(tokens_in, 0)
            + coalesce(tokens_out, 0)
            + coalesce(tokens_reasoning, 0)
        ) as total_tokens,
        avg(duration_s) as avg_duration_seconds
    from {{ ref('fct_agent_runs') }}
    group by model_id, harness, provider
),

efficiency_rows as (
    select
        'efficiency' as model_grain,
        efficiency_grain_key as model_key,
        cast(null as varchar) as model_id,
        model,
        harness,
        provider,
        efficiency_grain_key,
        cast(null as integer) as runs,
        run_count,
        passed_count,
        pass_rate_pct,
        cast(null as double) as spend_usd,
        total_cost_usd,
        avg_cost_usd,
        median_cost_usd,
        cost_per_passed_run_usd,
        cast(null as bigint) as tokens_in,
        cast(null as bigint) as tokens_cached,
        cast(null as bigint) as tokens_out,
        cast(null as double) as cache_hit_rate,
        cast(null as double) as gate_pass_rate,
        total_tokens,
        avg_duration_seconds
    from efficiency
)

select * from model_rows
union all select * from efficiency_rows