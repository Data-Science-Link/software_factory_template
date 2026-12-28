"""Fan out the four consolidated dbt marts into legacy site mart JSON shapes."""
from __future__ import annotations

from typing import Any


def _rows(data: Any) -> list[dict]:
    if isinstance(data, list):
        return [r for r in data if isinstance(r, dict)]
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return [r for r in data["rows"] if isinstance(r, dict)]
    return []


def _filter(rows: list[dict], grain_col: str, grain: str) -> list[dict]:
    return [r for r in rows if str(r.get(grain_col)) == grain]


def split_period_spend(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    daily = []
    for r in _filter(rows, "period_grain", "daily"):
        daily.append(
            {
                "spend_date": r.get("spend_date"),
                "runs": r.get("runs"),
                "spend_usd": r.get("spend_usd"),
                "tokens_in": r.get("tokens_in"),
                "tokens_cached": r.get("tokens_cached"),
                "tokens_out": r.get("tokens_out"),
                "actions_minutes": r.get("actions_minutes"),
            }
        )
    out["agg_spend_daily"] = daily

    weekly = []
    for r in _filter(rows, "period_grain", "weekly"):
        weekly.append(
            {
                k: r.get(k)
                for k in (
                    "week_start_utc",
                    "week_end_utc",
                    "iso_year",
                    "iso_week",
                    "runs",
                    "issues",
                    "spend_usd",
                    "budget_usd",
                    "budget_used_pct",
                    "over_budget",
                )
            }
        )
    out["agg_spend_weekly"] = weekly

    monthly = []
    for r in _filter(rows, "period_grain", "monthly"):
        monthly.append(
            {
                "month_start_utc": r.get("month_start_utc"),
                "runs": r.get("runs"),
                "issues": r.get("issues"),
                "spend_usd": r.get("spend_usd"),
                "budget_usd": r.get("budget_usd"),
                "budget_used_pct": r.get("budget_used_pct"),
                "over_budget": r.get("over_budget"),
            }
        )
    out["agg_spend_monthly"] = monthly

    cfo = []
    for r in _filter(rows, "period_grain", "monthly_cfo"):
        cfo.append(
            {
                k: r.get(k)
                for k in (
                    "month_start",
                    "run_count",
                    "distinct_issues",
                    "total_cost_usd",
                    "monthly_budget_usd",
                    "budget_used_pct",
                    "pass_rate_pct",
                    "avg_cost_per_issue_usd",
                )
            }
        )
    out["mart_monthly_cfo"] = cfo

    rate = []
    for r in _filter(rows, "period_grain", "run_rate"):
        rate.append(
            {
                k: r.get(k)
                for k in (
                    "as_of_date",
                    "month_start",
                    "days_elapsed",
                    "days_in_month",
                    "mtd_variable_usd",
                    "trailing_7d_usd_per_day",
                    "trailing_30d_usd_per_day",
                    "projected_month_end_variable_usd",
                    "fixed_costs_month_usd",
                    "total_mtd_usd",
                    "projected_month_end_total_usd",
                    "deepinfra_budget_usd",
                    "budget_used_pct",
                    "actions_minutes_mtd",
                    "actions_minutes_quota",
                    "actions_minutes_used_pct",
                )
            }
        )
    out["rpt_run_rate"] = rate
    return out


def split_work_spend(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    issues = []
    for r in _filter(rows, "work_grain", "issue"):
        issues.append(
            {
                k: r.get(k)
                for k in (
                    "issue",
                    "runs",
                    "spend_usd",
                    "cap_headroom_usd",
                    "predicted_usd",
                    "variance_usd",
                    "last_outcome",
                    "last_run_at_utc",
                )
            }
        )
    out["agg_spend_by_issue"] = issues

    prs = []
    for r in _filter(rows, "work_grain", "pr"):
        prs.append(
            {
                k: r.get(k)
                for k in (
                    "pr",
                    "issue",
                    "runs",
                    "spend_usd",
                    "predicted_usd",
                    "first_run_at_utc",
                    "last_outcome",
                )
            }
        )
    out["agg_spend_by_pr"] = prs

    wt = []
    for r in _filter(rows, "work_grain", "work_type"):
        wt.append(
            {
                "work_type": r.get("work_type"),
                "run_count": r.get("runs"),
                "pass_count": r.get("pass_count"),
                "pass_rate_pct": r.get("pass_rate_pct"),
                "total_actual_cost_usd": r.get("total_actual_cost_usd"),
                "avg_cost_usd": r.get("avg_cost_usd"),
                "cost_share_pct": r.get("cost_share_pct"),
                "total_tokens_in": r.get("total_tokens_in"),
                "total_tokens_cached": r.get("total_tokens_cached"),
                "total_tokens_out": r.get("total_tokens_out"),
                "total_actions_minutes": r.get("total_actions_minutes"),
            }
        )
    out["mart_spend_by_work_type"] = wt

    fva = []
    for r in _filter(rows, "work_grain", "forecast"):
        fva.append(
            {
                "grain": r.get("grain"),
                "grain_key": r.get("grain_key"),
                "runs": r.get("runs"),
                "predicted_usd": r.get("predicted_usd_fva"),
                "actual_usd": r.get("actual_usd"),
                "median_tokens_in": r.get("median_tokens_in"),
                "median_tokens_cached": r.get("median_tokens_cached"),
                "median_tokens_out": r.get("median_tokens_out"),
                "error_pct": r.get("error_pct"),
            }
        )
    out["fct_forecast_vs_actual"] = fva

    compliance = []
    for r in _filter(rows, "work_grain", "compliance"):
        compliance.append(
            {
                k: r.get(k)
                for k in (
                    "issue",
                    "runs",
                    "spend_usd",
                    "issue_target_usd",
                    "issue_cap_usd",
                    "under_target",
                    "under_cap",
                )
            }
        )
    out["rpt_issue_target_compliance"] = compliance

    planned = []
    for r in _filter(rows, "work_grain", "planned"):
        planned.append(
            {
                k: r.get(k)
                for k in (
                    "issue",
                    "title",
                    "priority",
                    "risk",
                    "is_selected",
                    "estimate_usd",
                    "predicted_basis",
                    "low_usd",
                    "high_usd",
                    "range_note",
                )
            }
        )
    out["fct_planned_work_forecast"] = planned

    summary = []
    for r in _filter(rows, "work_grain", "forecast_summary"):
        summary.append(
            {
                k: r.get(k)
                for k in (
                    "planned_count",
                    "forecast_usd",
                    "low_usd",
                    "high_usd",
                    "month_budget_remaining",
                    "week_budget_remaining",
                    "verdict",
                )
            }
        )
    out["rpt_forecast_summary"] = summary
    return out


def split_model_spend(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    models = []
    for r in _filter(rows, "model_grain", "model"):
        models.append(
            {
                "model_id": r.get("model_id"),
                "runs": r.get("runs"),
                "tokens_in": r.get("tokens_in"),
                "tokens_cached": r.get("tokens_cached"),
                "tokens_out": r.get("tokens_out"),
                "spend_usd": r.get("spend_usd"),
                "cache_hit_rate": r.get("cache_hit_rate"),
                "gate_pass_rate": r.get("gate_pass_rate"),
            }
        )
    out["agg_spend_by_model"] = models

    eff = []
    for r in _filter(rows, "model_grain", "efficiency"):
        eff.append(
            {
                "model": r.get("model"),
                "harness": r.get("harness"),
                "provider": r.get("provider"),
                "efficiency_grain_key": r.get("efficiency_grain_key"),
                "run_count": r.get("run_count"),
                "passed_count": r.get("passed_count"),
                "pass_rate_pct": r.get("pass_rate_pct"),
                "total_cost_usd": r.get("total_cost_usd"),
                "avg_cost_usd": r.get("avg_cost_usd"),
                "median_cost_usd": r.get("median_cost_usd"),
                "cost_per_passed_run_usd": r.get("cost_per_passed_run_usd"),
                "total_tokens": r.get("total_tokens"),
                "avg_duration_seconds": r.get("avg_duration_seconds"),
            }
        )
    out["mart_model_efficiency"] = eff
    return out


def split_core_marts(
    period_rows: list[dict],
    work_rows: list[dict],
    model_rows: list[dict],
) -> dict[str, list[dict]]:
    merged: dict[str, list[dict]] = {}
    for part in (
        split_period_spend(period_rows),
        split_work_spend(work_rows),
        split_model_spend(model_rows),
    ):
        merged.update(part)
    return merged