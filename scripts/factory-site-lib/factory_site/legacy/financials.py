"""Old Financials page. Replaced by #326."""

from .common import _load_budget, esc, placeholder_html, render_copyable_codeblock
from .financials_data import (
    _assert_non_negative_spend,
    _compliance_summary_rows,
    _compute_mart_spend_by_work_type,
    _financials_as_of,
    _format_utc_chicago,
    _issue_key,
    _load_marts,
    _mart_rows,
    _prediction_fields,
)
from .financials_tables import (
    _agent_runs_table,
    _render_model_efficiency_table,
    _render_monthly_cfo_table,
    _render_spend_by_work_type_table,
)


def _card(class_warn, title, amount_html, detail_html):
    warn_cls = " warn" if class_warn else ""
    return (
        f'<div class="card{warn_cls}">'
        f"<h3>{esc(title)}</h3>"
        f'<p class="amount">{amount_html}</p>'
        f"<p>{detail_html}</p>"
        "</div>"
    )


def _budget_pacing_status(week_used, month_used, weekly_budget_usd, monthly_budget_usd):
    """Return (css_slug, label) for the Financials pacing badge."""
    has_week = weekly_budget_usd > 0
    has_month = monthly_budget_usd > 0
    if not has_week and not has_month:
        return "no-cap", "No cap set"
    pcts = []
    if has_week:
        pcts.append(float(week_used))
    if has_month:
        pcts.append(float(month_used))
    peak = max(pcts) if pcts else 0.0
    if peak >= 100.0:
        return "over-budget", "Over budget"
    if peak >= 75.0:
        return "watch", "Watch"
    return "on-track", "On track"


def _financials_pacing_banner(
    week_used,
    month_used,
    week_spend,
    month_spend,
    weekly_budget_usd,
    monthly_budget_usd,
):
    slug, label = _budget_pacing_status(
        week_used, month_used, weekly_budget_usd, monthly_budget_usd
    )
    summary_bits = []
    if weekly_budget_usd > 0:
        summary_bits.append(
            "Week {:.1f}% (${:.2f} of ${:.2f})".format(
                week_used, week_spend, weekly_budget_usd
            )
        )
    else:
        summary_bits.append("Week ${:.2f} (no weekly cap)".format(week_spend))
    if monthly_budget_usd > 0:
        summary_bits.append(
            "Month {:.1f}% (${:.2f} of ${:.2f})".format(
                month_used, month_spend, monthly_budget_usd
            )
        )
    else:
        summary_bits.append("Month ${:.2f} (no monthly cap)".format(month_spend))
    summary = " · ".join(summary_bits)
    review_cmd = (
        "python3 scripts/factory-monthly-review.py\n"
        "python3 scripts/factory-cost-digest.py"
    )
    return (
        '<section id="financials-pacing-banner" '
        'class="financials-pacing financials-pacing--{}" '
        'aria-label="Budget pacing status">'.format(esc(slug))
        + '<div class="financials-pacing-head">'
        + '<span id="financials-pacing-status" class="financials-pacing-badge">'
        + esc(label)
        + "</span>"
        + '<p class="financials-pacing-summary">'
        + esc(summary)
        + "</p></div>"
        + '<div class="financials-pacing-hint">'
        + '<p class="financials-pacing-hint-label">Owner review commands</p>'
        + render_copyable_codeblock(review_cmd, "financials-review-cmd")
        + "</div></section>"
    )


def financials_html(data_dir, repo_root=".", as_of_utc=None):
    """Generate the Financials tab content from marts data."""
    marts_dir, marts = _load_marts(data_dir)
    if marts_dir is None or not marts:
        return placeholder_html("Financials")

    budget_data = _load_budget(repo_root)
    weekly_budget_usd = float(budget_data.get("weekly_usd", 0) or 0)
    monthly_budget_usd = float(budget_data.get("monthly_usd", 0) or 0)
    issue_target_usd = float(budget_data.get("issue_target_usd", 0.15) or 0.15)
    issue_cap_usd = float(budget_data.get("issue_cap_usd", 1.0) or 1.0)
    warn_pct = float(budget_data.get("warn_pct", 80) or 80)
    fixed_costs_monthly_usd = float(budget_data.get("fixed_costs_monthly_usd", 0) or 0)
    actions_minutes_month = int(budget_data.get("actions_minutes_month", 0) or 0)

    rpt_run_rate = marts.get("rpt_run_rate", [])
    agg_spend_weekly = marts.get("agg_spend_weekly", [])
    agg_spend_monthly = marts.get("agg_spend_monthly", [])
    agg_spend_by_issue = marts.get("agg_spend_by_issue", [])
    rpt_issue_target_compliance = marts.get("rpt_issue_target_compliance", [])
    agg_spend_by_model = marts.get("agg_spend_by_model", [])
    fct_forecast_vs_actual = marts.get("fct_forecast_vs_actual", [])
    fct_agent_runs = marts.get("fct_agent_runs", [])
    mart_model_efficiency = _mart_rows(marts, repo_root, "mart_model_efficiency")
    mart_monthly_cfo = _mart_rows(marts, repo_root, "mart_monthly_cfo")
    mart_spend_by_work_type = _mart_rows(marts, repo_root, "mart_spend_by_work_type")
    if not mart_spend_by_work_type and fct_agent_runs:
        mart_spend_by_work_type = _compute_mart_spend_by_work_type(fct_agent_runs)

    _assert_non_negative_spend(rpt_run_rate, "rpt_run_rate")
    _assert_non_negative_spend(agg_spend_weekly, "agg_spend_weekly")
    _assert_non_negative_spend(agg_spend_monthly, "agg_spend_monthly")
    _assert_non_negative_spend(agg_spend_by_issue, "agg_spend_by_issue")
    for name, collection in (
        ("agg_spend_by_model", agg_spend_by_model),
        ("fct_forecast_vs_actual", fct_forecast_vs_actual),
        ("fct_agent_runs", fct_agent_runs),
        ("rpt_issue_target_compliance", rpt_issue_target_compliance),
    ):
        for item in collection:
            if not isinstance(item, dict):
                raise ValueError(f"Expected dict in {name}, got {type(item)}: {item}")
        _assert_non_negative_spend(collection, name)
    _assert_non_negative_spend(mart_model_efficiency, "mart_model_efficiency")
    _assert_non_negative_spend(
        mart_spend_by_work_type, "mart_spend_by_work_type"
    )
    for row in mart_monthly_cfo:
        if not isinstance(row, dict):
            raise ValueError(
                f"Expected dict in mart_monthly_cfo, got {type(row)}: {row}"
            )

    as_of = _financials_as_of(as_of_utc, rpt_run_rate)
    parts = []

    rate = rpt_run_rate[0] if rpt_run_rate else {}
    week_spend = float(rate.get("trailing_7d_usd_per_day", 0) or 0) * 7
    month_spend = float(rate.get("mtd_variable_usd", 0) or 0)
    week_used = (week_spend / weekly_budget_usd * 100) if weekly_budget_usd > 0 else 0
    month_used = (month_spend / monthly_budget_usd * 100) if monthly_budget_usd > 0 else 0
    week_budget_detail = (
        f"of ${weekly_budget_usd:.2f} budget ({week_used:.1f}%)"
        if weekly_budget_usd > 0
        else "no budget set"
    )
    month_budget_detail = (
        f"of ${monthly_budget_usd:.2f} budget ({month_used:.1f}%)"
        if monthly_budget_usd > 0
        else "no budget set"
    )

    parts.append(
        _financials_pacing_banner(
            week_used,
            month_used,
            week_spend,
            month_spend,
            weekly_budget_usd,
            monthly_budget_usd,
        )
    )

    parts.append('<h2>Headline Cards <small>(source: rpt_run_rate)</small></h2>')
    parts.append('<div class="cards">')
    parts.append(_card(week_used >= warn_pct, "This Week", f"${week_spend:.2f}", week_budget_detail))
    parts.append(_card(month_used >= warn_pct, "Month-to-Date", f"${month_spend:.2f}", month_budget_detail))
    proj_var = float(rate.get("projected_month_end_variable_usd", 0) or 0)
    proj_total = float(rate.get("projected_month_end_total_usd", 0) or 0)
    parts.append(
        _card(
            False,
            "Projected Month-End",
            f"${proj_var:.2f}",
            f"total incl. fixed: ${proj_total:.2f}",
        )
    )
    fixed_mtd = float(rate.get("fixed_costs_month_usd", fixed_costs_monthly_usd) or 0)
    parts.append(_card(False, "Fixed Costs", f"${fixed_mtd:.2f}", "monthly fixed costs"))
    total_mtd = float(rate.get("total_mtd_usd", 0) or 0)
    total_budget = monthly_budget_usd + fixed_costs_monthly_usd
    total_detail = (
        f"of ${total_budget:.2f} total budget" if total_budget > 0 else "no budget set"
    )
    parts.append(_card(False, "Total MTD", f"${total_mtd:.2f}", total_detail))
    actions_mtd = int(rate.get("actions_minutes_mtd", 0) or 0)
    actions_pct = float(rate.get("actions_minutes_used_pct", 0) or 0)
    quota = int(rate.get("actions_minutes_quota", actions_minutes_month) or actions_minutes_month)
    parts.append(
        _card(
            actions_pct >= warn_pct,
            "Actions Minutes",
            f"{actions_mtd} min",
            f"of {quota} min ({actions_pct:.1f}%)",
        )
    )
    parts.append("</div>")

    parts.append(
        '<h2>Budget vs Spend <small>(sources: agg_spend_weekly, agg_spend_monthly)</small></h2>'
    )
    from ..charts import svg_chart_monthly, svg_chart_weekly

    svg_weekly, table_weekly = svg_chart_weekly(
        agg_spend_weekly, weekly_budget_usd, as_of_date=as_of
    )
    parts.append("<h3>Weekly Spend (Last 12 Weeks)</h3>")
    parts.append(svg_weekly)
    parts.append('<details><summary>Table fallback</summary>')
    parts.append(table_weekly)
    parts.append("</details>")

    svg_monthly, table_monthly = svg_chart_monthly(
        agg_spend_monthly, monthly_budget_usd, as_of_date=as_of
    )
    parts.append("<h3>Monthly Spend (Last 6 Months)</h3>")
    parts.append(svg_monthly)
    parts.append('<details><summary>Table fallback</summary>')
    parts.append(table_monthly)
    parts.append("</details>")

    parts.append(
        '<h2>Monthly CFO summary <small>(source: mart_monthly_cfo)</small></h2>'
    )
    parts.append(_render_monthly_cfo_table(mart_monthly_cfo))

    parts.append(
        '<h2>Spend by Work Type (Coding vs. Review) '
        "<small>(source: mart_spend_by_work_type)</small></h2>"
    )
    parts.append(_render_spend_by_work_type_table(mart_spend_by_work_type))

    parts.append(
        "<h2>Per-Issue Economics <small>(sources: agg_spend_by_issue, rpt_issue_target_compliance)</small></h2>"
    )
    compliance_map = {}
    for row in rpt_issue_target_compliance:
        if not isinstance(row, dict):
            continue
        issue = _issue_key(row)
        if issue is None:
            continue
        compliance_map[issue] = row

    if agg_spend_by_issue:
        top_issues = sorted(
            agg_spend_by_issue, key=lambda x: float(x.get("spend_usd", 0) or 0), reverse=True
        )[:15]
        parts.append("<table>")
        parts.append(
            "<thead><tr><th>Issue</th><th>Runs</th><th>Spend</th>"
            "<th>Under Target</th><th>Under Cap</th><th>Headroom</th></tr></thead><tbody>"
        )
        for issue in top_issues:
            issue_num = _issue_key(issue)
            runs = issue.get("runs", 0)
            spend = float(issue.get("spend_usd", 0) or 0)
            comp = compliance_map.get(issue_num, {})
            if "under_target" in comp:
                under_target = "✓" if comp.get("under_target") else "✗"
            else:
                under_target = "✓" if spend <= issue_target_usd else "✗"
            if "under_cap" in comp:
                under_cap = "✓" if comp.get("under_cap") else "✗"
            else:
                under_cap = "✓" if spend <= issue_cap_usd else "✗"
            headroom = issue.get("cap_headroom_usd")
            if headroom is None:
                headroom = max(0.0, issue_cap_usd - spend)
            else:
                headroom = float(headroom)
            parts.append("<tr>")
            parts.append(f"<td>#{esc(issue_num)}</td>")
            parts.append(f"<td>{esc(runs)}</td>")
            parts.append(f"<td>${spend:.4f}</td>")
            parts.append(f"<td>{under_target}</td>")
            parts.append(f"<td>{under_cap}</td>")
            parts.append(f"<td>${headroom:.4f}</td>")
            parts.append("</tr>")
        parts.append("</tbody></table>")

        under_target_pct, over_cap_count = _compliance_summary_rows(
            rpt_issue_target_compliance, issue_target_usd, issue_cap_usd
        )
        if under_target_pct is not None:
            parts.append("<h3>Compliance Summary</h3>")
            parts.append(
                f"<p>{under_target_pct:.1f}% of issues under target (${issue_target_usd:.2f})</p>"
            )
            parts.append(
                f"<p>{int(over_cap_count)} issues over cap (${issue_cap_usd:.2f})</p>"
            )
    else:
        parts.append("<p>No per-issue data available.</p>")

    parts.append(
        "<h2>By Model and Work Type <small>(sources: agg_spend_by_model, fct_agent_runs)</small></h2>"
    )
    if agg_spend_by_model:
        parts.append("<h3>By model (mart aggregate)</h3>")
        parts.append("<table>")
        parts.append(
            "<thead><tr><th>Model</th><th>Spend</th><th>Runs</th><th>Gate pass rate</th>"
            "</tr></thead><tbody>"
        )
        for row in sorted(agg_spend_by_model, key=lambda r: str(r.get("model_id", ""))):
            model = row.get("model_id") or row.get("model") or "Unknown"
            spend = float(row.get("spend_usd", 0) or 0)
            runs = int(row.get("runs", 0) or 0)
            gate = row.get("gate_pass_rate")
            gate_s = f"{float(gate) * 100:.1f}%" if isinstance(gate, (int, float)) else "—"
            parts.append(
                "<tr><td>{}</td><td>${:.4f}</td><td>{}</td><td>{}</td></tr>".format(
                    esc(model), spend, esc(runs), esc(gate_s)
                )
            )
        parts.append("</tbody></table>")

    work_groups = {}
    for row in fct_agent_runs:
        if not isinstance(row, dict):
            continue
        model = row.get("model_id") or row.get("model") or "Unknown"
        work_type = row.get("work_type") or "unknown"
        spend = float(row.get("actual_cost_usd", 0) or 0)
        key = (model, work_type)
        if key not in work_groups:
            work_groups[key] = {"spend": 0.0, "runs": 0}
        work_groups[key]["spend"] += spend
        work_groups[key]["runs"] += 1

    if work_groups:
        parts.append("<h3>By model and work type (agent runs)</h3>")
        parts.append("<table>")
        parts.append(
            "<thead><tr><th>Model</th><th>Work Type</th><th>Spend</th>"
            "<th>Runs</th><th>Avg Cost/Run</th></tr></thead><tbody>"
        )
        for model, work_type in sorted(work_groups.keys()):
            data = work_groups[(model, work_type)]
            avg = data["spend"] / data["runs"] if data["runs"] else 0.0
            parts.append(
                "<tr><td>{}</td><td>{}</td><td>${:.4f}</td><td>{}</td><td>${:.6f}</td></tr>".format(
                    esc(model),
                    esc(work_type),
                    data["spend"],
                    data["runs"],
                    avg,
                )
            )
        parts.append("</tbody></table>")
    elif not agg_spend_by_model:
        parts.append("<p>No model/work-type data available.</p>")

    parts.append(
        '<h2>Model Efficiency <small>(source: mart_model_efficiency)</small></h2>'
    )
    parts.append(_render_model_efficiency_table(mart_model_efficiency))

    parts.append(
        '<h2>Prediction Accuracy <small>(source: fct_forecast_vs_actual)</small></h2>'
    )
    skipped_count = 0
    valid_rows = []
    error_pcts = []
    if fct_forecast_vs_actual:
        for row in fct_forecast_vs_actual:
            pred, actual, abs_err = _prediction_fields(row)
            if pred is None:
                skipped_count += 1
                continue
            valid_rows.append((row, pred, actual, abs_err))
            if abs_err is not None:
                error_pcts.append(float(abs_err))
        if valid_rows:
            parts.append("<table>")
            parts.append(
                "<thead><tr><th>Grain</th><th>Key</th><th>Predicted</th>"
                "<th>Actual</th><th>|Error %|</th></tr></thead><tbody>"
            )
            for row, pred, actual, abs_err in sorted(
                valid_rows,
                key=lambda t: (str(t[0].get("grain", "")), str(t[0].get("grain_key", t[0].get("issue_number", "")))),
            ):
                grain = row.get("grain") or "issue"
                key = row.get("grain_key") or row.get("issue_number") or "—"
                err_s = f"{float(abs_err):.2f}%" if abs_err is not None else "—"
                parts.append(
                    "<tr><td>{}</td><td>{}</td><td>${:.4f}</td><td>${:.4f}</td><td>{}</td></tr>".format(
                        esc(grain),
                        esc(key),
                        float(pred),
                        float(actual or 0),
                        esc(err_s),
                    )
                )
            parts.append("</tbody></table>")

        if error_pcts:
            sorted_errs = sorted(error_pcts)
            median_error = sorted_errs[len(sorted_errs) // 2]
            worst_error = max(error_pcts)
            parts.append("<h3>Summary</h3>")
            parts.append("<table>")
            parts.append(
                "<thead><tr><th>Median |Error %|</th><th>Worst |Error %|</th>"
                "<th>Recalibrate priors</th></tr></thead><tbody><tr>"
            )
            parts.append(f"<td>{median_error:.2f}%</td>")
            parts.append(f"<td>{worst_error:.2f}%</td>")
            recalibrate = "YES" if median_error > 100.0 else "NO"
            parts.append(f"<td>{recalibrate}</td></tr></tbody></table>")
        if skipped_count:
            parts.append(
                f"<p>Note: {skipped_count} rows with null predictions were excluded from accuracy statistics.</p>"
            )
    else:
        parts.append("<p>No prediction accuracy data available.</p>")

    parts.append('<h2>Agent runs <small>(source: fct_agent_runs)</small></h2>')
    parts.append(_agent_runs_table(fct_agent_runs))

    parts.append('<h2>Data Freshness <small>(source: fct_agent_runs)</small></h2>')
    if fct_agent_runs:
        timestamps = []
        invalid_records = 0
        for row in fct_agent_runs:
            ts = row.get("started_at_utc") or row.get("ended_at_utc") or ""
            if not row.get("run_id") or not ts:
                invalid_records += 1
                continue
            timestamps.append(ts)
        if timestamps:
            latest_run = max(timestamps)
            utc_s, chicago_s = _format_utc_chicago(latest_run)
            parts.append("<table>")
            parts.append(
                "<thead><tr><th>Latest Run Time (UTC)</th><th>Latest Run Time (America/Chicago)</th>"
                "<th>Total Records</th><th>Invalid Records Skipped</th></tr></thead><tbody><tr>"
            )
            parts.append(
                f"<td>{utc_s}</td><td>{chicago_s}</td>"
                f"<td>{len(fct_agent_runs)}</td><td>{invalid_records}</td>"
            )
            parts.append("</tr></tbody></table>")
        else:
            parts.append("<p>No valid run times found.</p>")
    else:
        parts.append("<p>No data freshness information available.</p>")

    return "\n".join(parts)
