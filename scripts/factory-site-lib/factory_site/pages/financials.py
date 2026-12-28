"""Financials tab: executive summary, spend, and the planned-work forecast."""
from __future__ import annotations

from ..charts import (
    combo_svg,
    gauge_svg,
    hstack_svg,
    normalize_monthly_series,
    normalize_weekly_series,
    scatter_svg,
    sparkline_svg,
)
from ..components import (
    callout,
    data_table,
    empty_state,
    esc,
    pill,
    progress_bar,
    section,
    stat,
    svg_figure,
)
from .financials_html import (
    _forecast_view,
    _health_line,
    _issue_rows,
    _cfo_table,
    _efficiency_table,
    _model_table,
    _range_text,
    _share_segments,
    _work_table,
)
from .local_ai_roi_html import render_financials_roi
from .takeaways import alternatives_section, financials_takeaway
from .financials_data import (
    assert_non_negative,
    as_of_date,
    backlog_health,
    bias_sentence,
    build_forecast_rows,
    compliance_counts,
    format_utc_chicago,
    has_mart_files,
    latest_run,
    load_backlog,
    load_budget,
    load_mart,
    mart_names,
    format_usd_rollup,
    money,
    month_spend,
    usd_rollup_html,
    usd_unit_html,
    pacing,
    pct,
    pr_scatter_points,
    prediction_points,
    short_model,
    spend_by_work_type,
    titles_by_issue,
    week_spend,
    zero_runs,
)

_BUDGET_NUMBERS = (
    "weekly_usd",
    "monthly_usd",
    "issue_target_usd",
    "issue_cap_usd",
    "fixed_costs_monthly_usd",
    "actions_minutes_month",
    "warn_pct",
)


def _budget_numbers(data):
    out = {
        "weekly_usd": 0.0,
        "monthly_usd": 0.0,
        "issue_target_usd": 0.15,
        "issue_cap_usd": 1.0,
        "fixed_costs_monthly_usd": 0.0,
        "actions_minutes_month": 0,
        "warn_pct": 80,
    }
    for key in _BUDGET_NUMBERS:
        if key not in data or data[key] is None:
            continue
        if key in ("actions_minutes_month", "warn_pct"):
            try:
                out[key] = int(data[key])
            except (TypeError, ValueError):
                pass
        else:
            try:
                out[key] = float(data[key])
            except (TypeError, ValueError):
                pass
    return out


def _note(names):
    if len(names) == 1:
        return '<p class="source-note">source: {}</p>'.format(esc(names[0]))
    return '<p class="source-note">sources: {}</p>'.format(esc(", ".join(names)))


def _switch(name, choices):
    buttons = []
    for target, label, pressed in choices:
        buttons.append(
            '<button type="button" aria-pressed="{pressed}" data-fin-target="{target}">{label}</button>'.format(
                pressed="true" if pressed else "false",
                target=esc(target),
                label=esc(label),
            )
        )
    return '<div class="fin-switch" data-fin-switch="{}" role="group">{}</div>'.format(
        esc(name), "".join(buttons)
    )


def _panel(name, value, body):
    return '<div class="fin-panel" data-fin-panel="{}" data-fin-value="{}">{}</div>'.format(
        esc(name), esc(value), body
    )




def _fallback_table(caption, series, budget):
    rows = []
    for row in series:
        spend = float(row.get("spend_usd") or 0)
        if budget <= 0:
            status = "no budget set"
            budget_cell = "no budget set"
        else:
            status = "over" if spend > budget else "within budget"
            budget_cell = format_usd_rollup(budget)
        rows.append([row.get("label") or "", format_usd_rollup(spend), budget_cell, status])
    table = data_table(caption, ["Period", "Spend", "Budget", "Status"], rows, numeric_cols=(1, 2))
    return "<details><summary>Table fallback</summary>{}</details>".format(table)


def _chart_block(title, desc, series, budget):
    svg = combo_svg(series, budget)
    figure = svg_figure(title, desc, svg, title) if svg else empty_state(title, "No periods to chart.")
    return figure + _fallback_table(title, series, budget)



def _summary_sentence(rate, budget, selected, forecast, range_txt):
    monthly = float(budget.get("monthly_usd") or 0)
    mtd = month_spend(rate)
    if monthly > 0:
        month_bit = "{} of {} budget ({}).".format(
            money(mtd), money(monthly), pct(mtd / monthly * 100.0)
        )
    else:
        month_bit = "{} (no budget set).".format(money(mtd))
    projected = rate.get("projected_month_end_variable_usd") if rate else None
    proj_bit = " Projected month-end {}.".format(money(projected)) if projected is not None else ""
    count = len(selected)
    plan = " Planned work: {} {}, forecast {} (range {}).".format(
        count, "issue" if count == 1 else "issues", money(forecast), range_txt
    )
    return "This month: " + month_bit + proj_bit + plan


def render_financials(ctx):
    if not has_mart_files(ctx.data_dir) and load_backlog(ctx.data_dir) is None:
        return (
            "<h2>Financials</h2>"
            '<div class="placeholder"><p>This tab is not available yet. It will be '
            "filled in by a later sub-issue.</p></div>"
        )
    budget_raw, budget_present = load_budget(ctx.repo_root)
    budget = _budget_numbers(budget_raw)
    names = (
        "rpt_run_rate",
        "agg_spend_weekly",
        "agg_spend_monthly",
        "agg_spend_by_issue",
        "agg_spend_by_model",
        "fct_forecast_vs_actual",
        "rpt_issue_target_compliance",
        "fct_agent_runs",
        "mart_spend_by_work_type",
        "mart_model_efficiency",
        "mart_monthly_cfo",
        "agg_spend_by_pr",
    )
    loaded = {name: load_mart(ctx.data_dir, name) for name in names}
    for name, (_present, rows) in loaded.items():
        assert_non_negative(rows, name)
    rate_rows = loaded["rpt_run_rate"][1]
    rate = rate_rows[0] if rate_rows else None
    weekly = loaded["agg_spend_weekly"][1]
    monthly = loaded["agg_spend_monthly"][1]
    by_issue = loaded["agg_spend_by_issue"][1]
    by_model = loaded["agg_spend_by_model"][1]
    actuals = loaded["fct_forecast_vs_actual"][1]
    compliance = loaded["rpt_issue_target_compliance"][1]
    agent_rows = loaded["fct_agent_runs"][1]
    work_present, work_rows = loaded["mart_spend_by_work_type"]
    if not work_present:
        work_rows = spend_by_work_type(agent_rows)
    efficiency = loaded["mart_model_efficiency"][1]
    prs = loaded["agg_spend_by_pr"][1]
    cfo_present, cfo_rows = loaded["mart_monthly_cfo"]
    forecast_present, forecast_rows = load_mart(ctx.data_dir, "fct_planned_work_forecast")
    backlog = load_backlog(ctx.data_dir)
    if not forecast_present:
        forecast_rows = build_forecast_rows(backlog, by_issue, actuals, budget)
    selected = [row for row in forecast_rows if row.get("is_selected")]
    everyone = list(forecast_rows)
    as_of = as_of_date(rate, ctx.build_time)
    repo_url = (ctx.identity or {}).get("url") or ""
    titles = titles_by_issue(backlog)
    parts = []
    parts.append(
        financials_takeaway(
            rate, budget, prs, agent_rows, weekly, ctx.data_mode == "sample",
        )
    )
    parts.append(alternatives_section())
    parts.append(
        _executive(
            ctx, rate, budget, budget_present, weekly, as_of, compliance, prs,
            agent_rows, selected,
        )
    )
    parts.append(render_financials_roi(agent_rows, prs, monthly, rate, ctx.data_mode == "sample"))
    parts.append(_budget_section(weekly, monthly, budget, as_of))
    parts.append(_spend_section(work_rows, by_model, efficiency, cfo_rows))
    parts.append(_issues_section(by_issue, prs, titles, repo_url, budget))
    parts.append(_accuracy_section(actuals, prs))
    parts.append(
        _forecast_section(selected, everyone, rate, budget, repo_url, backlog, cfo_present, cfo_rows)
    )
    parts.append(_freshness(ctx, agent_rows, rate))
    return "\n".join(parts)


def _nest(block, extra):
    """Put a meter or chart inside the stat card so it cannot paint past the border."""
    if not extra:
        return '<div class="kpi">{}</div>'.format(block)
    if block.endswith("</div>"):
        block = block[:-6] + extra + "</div>"
    else:
        block = block + extra
    return '<div class="kpi">{}</div>'.format(block)


def _executive(ctx, rate, budget, budget_present, weekly, as_of, compliance, prs, agent_rows, selected):
    if zero_runs(agent_rows, weekly, rate):
        body = empty_state(
            "No runs yet",
            "This build has no factory run records, so the summary does not show zero-dollar KPIs.",
        )
        return section("summary", "Executive summary", "", body + _note(["rpt_run_rate"]))
    week = week_spend(rate)
    month = month_spend(rate)
    weekly_budget = float(budget["weekly_usd"])
    monthly_budget = float(budget["monthly_usd"])
    week_pct = (week / weekly_budget * 100.0) if weekly_budget > 0 else 0.0
    month_pct = (month / monthly_budget * 100.0) if monthly_budget > 0 else 0.0
    label, tone = pacing(
        week_pct, month_pct, weekly_budget > 0, monthly_budget > 0, budget["warn_pct"]
    )
    forecast = sum(float(row.get("estimate_usd") or 0) for row in selected)
    sentence = _summary_sentence(rate, budget, selected, forecast, _range_text(selected))
    week_sub = (
        "of {} ({})".format(money(weekly_budget), pct(week_pct))
        if weekly_budget > 0
        else "no budget set"
    )
    month_sub = (
        "of {} ({})".format(money(monthly_budget), pct(month_pct))
        if monthly_budget > 0
        else "no budget set"
    )
    counts = compliance_counts(compliance)
    if counts:
        under, total, over_cap = counts
        share = (under / total * 100.0) if total else 0.0
        comply = "{} ({} of {})".format(pct(share), under, total)
        cap_sub = "cap breaches: {}".format(over_cap)
    else:
        comply = "—"
        cap_sub = "no compliance rows"
    pr_values = [float(row.get("spend_usd") or 0) for row in prs]
    avg = (sum(pr_values) / len(pr_values)) if pr_values else None
    series = normalize_weekly_series(weekly, as_of, n=8)
    spark = sparkline_svg([row["spend_usd"] for row in series])
    note = (
        '<p class="source-note">Merge flag is not collected; '
        "this is the mean spend of runs that opened a PR.</p>"
    )
    tiles = (
        '<div class="kpi-grid">'
        "{week}{month}{avg}{comply}"
        "</div>"
    ).format(
        week=_nest(
            stat(
                "This week",
                usd_rollup_html(week),
                week_sub,
                tone if weekly_budget and week > weekly_budget else "",
                value_html=True,
            ),
            progress_bar(week, weekly_budget or 1, "bad" if weekly_budget and week > weekly_budget else "ok"),
        ),
        month=_nest(
            stat(
                "Month to date",
                usd_rollup_html(month),
                month_sub,
                tone if monthly_budget and month > monthly_budget else "",
                value_html=True,
            ),
            gauge_svg(month_pct if monthly_budget else 0),
        ),
        avg=_nest(
            stat(
                "Avg per PR",
                usd_unit_html(avg) if avg is not None else "—",
                "last 8 weeks",
                value_html=avg is not None,
            ),
            spark + note,
        ),
        comply=_nest(
            stat("Issues at or under target", comply, cap_sub, "bad" if counts and counts[2] else "ok"),
            "",
        ),
    )
    secondary = (
        '<div class="kpi-grid kpi-secondary">'
        "{fixed}{actions}"
        "</div>"
    ).format(
        fixed=stat(
            "Fixed costs",
            usd_rollup_html(budget["fixed_costs_monthly_usd"]),
            "per month" if budget_present else "budget file missing",
            value_html=True,
        ),
        actions=stat(
            "Actions minutes",
            "{} min".format(int(float(rate.get("actions_minutes_mtd") or 0))) if rate else "—",
            "of {} min ({})".format(
                int(budget["actions_minutes_month"]),
                pct(rate.get("actions_minutes_used_pct") if rate else None),
            ),
        ),
    )
    body = pill(label, tone) + '<p class="lede fin-num">{}</p>'.format(esc(sentence)) + tiles + secondary
    return section(
        "summary",
        "Executive summary",
        "So what? This is the 15-second cost picture: pacing against budget, average pull-request spend, and whether issues stayed under the target.",
        body + _note(["rpt_run_rate", "agg_spend_weekly", "agg_spend_by_pr", "rpt_issue_target_compliance"]),
    )


def _budget_section(weekly, monthly, budget, as_of):
    weeks = normalize_weekly_series(weekly, as_of, n=12)
    months = normalize_monthly_series(monthly, as_of, n=6)
    week_html = _chart_block(
        "Weekly spend",
        "Last 12 ISO weeks of variable spend against the weekly budget.",
        weeks,
        float(budget["weekly_usd"]),
    )
    month_html = _chart_block(
        "Monthly spend",
        "Last 6 months of variable spend against the monthly budget.",
        months,
        float(budget["monthly_usd"]),
    )
    body = (
        _switch("budget", [("week", "Weekly", True), ("month", "Monthly", False)])
        + _panel("budget", "week", week_html)
        + _panel("budget", "month", month_html)
        + _note(["agg_spend_weekly", "agg_spend_monthly"])
    )
    return section(
        "budget",
        "Budget vs actual",
        "So what? The bars show whether weekly and monthly spend stayed inside the written budget.",
        body,
    )


def _spend_section(work_rows, by_model, efficiency, cfo_rows):
    if not work_rows and not by_model:
        body = empty_state("No spend by work type", "No spend-by-work-type data available.")
    else:
        work_fig = ""
        if work_rows:
            work_fig = svg_figure(
                "Spend by work type",
                "Share of variable spend by work type.",
                hstack_svg(_share_segments(work_rows, "work_type", "total_actual_cost_usd")),
                "Share of spend",
            ) + _work_table(work_rows)
        model_fig = ""
        if by_model:
            model_fig = svg_figure(
                "Spend by model",
                "Share of variable spend by model.",
                hstack_svg(_share_segments(by_model, "model_id", "spend_usd")),
                "Share of spend",
            ) + _model_table(by_model, efficiency)
        elif efficiency:
            model_fig = empty_state("No model spend rows", "Model efficiency is present without a spend rollup.")
        else:
            model_fig = empty_state("No model efficiency mart data", "agg_spend_by_model is empty.")
        body = (
            _switch("spend", [("work", "By work type", True), ("model", "By model", False)])
            + _panel("spend", "work", work_fig or empty_state("No spend by work type", "No spend-by-work-type data available."))
            + _panel("spend", "model", model_fig + _efficiency_table(efficiency) + _cfo_table(cfo_rows))
        )
    return section(
        "where",
        "Where the money goes",
        "",
        body + _note(["mart_spend_by_work_type", "agg_spend_by_model", "mart_model_efficiency"]),
    )


def _issues_section(by_issue, prs, titles, repo_url, budget):
    rows, count = _issue_rows(
        by_issue, prs, titles, repo_url, budget["issue_target_usd"], budget["issue_cap_usd"]
    )
    if not rows:
        body = empty_state("No issue spend", "No per-issue rows in this build.")
    else:
        show = ""
        if count > 10:
            show = '<button type="button" class="btn" data-fin-show="issues">Show all</button>'
        body = (
            '<div class="table-scroll" id="fin-issues"><table class="fin-sortable">'
            "<caption>Cost per issue and PR</caption><thead><tr>"
            '<th><button type="button" data-sort="issue" data-sort-type="number">Issue</button></th>'
            "<th>PR</th>"
            '<th><button type="button" data-sort="runs" data-sort-type="number">Runs</button></th>'
            '<th><button type="button" data-sort="spend" data-sort-type="number">Spend</button></th>'
            "<th>Vs target</th><th>Status</th></tr></thead><tbody>"
            + "".join(rows)
            + "</tbody></table></div>"
            + show
        )
    return section(
        "issues",
        "Cost per issue and PR",
        "",
        body + _note(["agg_spend_by_issue", "agg_spend_by_pr"]),
    )


def _accuracy_section(actuals, prs):
    points, missing, complexity = prediction_points(actuals)
    sentence, median_abs = bias_sentence(points)
    flag = ""
    if median_abs is not None and median_abs > 100:
        flag = callout("warn", "Recalibrate priors: median absolute error exceeds 100%.")
    chart_points = pr_scatter_points(prs)
    series_name = "Pull request"
    if len(chart_points) < 2:
        chart_points = points
        series_name = "Issue"
    if len(chart_points) >= 2:
        figure = svg_figure(
            "Predicted vs actual",
            "Each point is one {}. The dashed line is perfect prediction.".format(series_name.lower()),
            scatter_svg(chart_points, series_name=series_name),
            sentence,
        )
    elif chart_points:
        figure = empty_state(
            "Not enough predictions to chart",
            "Only 1 row has both a prediction and an actual. "
            "A scatter needs at least two before a perfect-prediction line is meaningful.",
        )
    else:
        figure = empty_state(
            "No prediction points",
            "No row had both a prediction and an actual.",
        )
    comp_rows = []
    for row in complexity:
        comp_rows.append(
            [
                str(row.get("grain_key") or ""),
                str(row.get("runs") or 0),
                money(row.get("predicted_usd"), unit=True),
                money(row.get("actual_usd"), unit=True),
                pct(row.get("error_pct")),
            ]
        )
    comp = (
        data_table(
            "Error by complexity",
            ["Complexity", "Runs", "Predicted", "Actual", "Error"],
            comp_rows,
            numeric_cols=(1, 2, 3, 4),
        )
        if comp_rows
        else ""
    )
    counted = "{} run{} had no prediction".format(missing, "" if missing == 1 else "s")
    if missing:
        counted += ". Rows with null predictions were excluded"
    body = figure + flag + "<p>{}</p>".format(esc(sentence)) + "<p>{}.</p>".format(esc(counted)) + comp
    return section("accuracy", "Prediction accuracy", "", body + _note(["fct_forecast_vs_actual"]))


def _forecast_section(selected, everyone, rate, budget, repo_url, backlog, cfo_present, cfo_rows):
    if not everyone:
        view = empty_state(
            "Nothing is selected for the factory yet.",
            "Add the factory:selected label to an issue to see what it would cost.",
        )
        selected_html = view
        all_html = view
    else:
        if not selected:
            selected_html = empty_state(
                "Nothing is selected for the factory yet.",
                "Add the factory:selected label to an issue to see what it would cost.",
            )
        else:
            selected_html = _forecast_view(selected, rate, budget, repo_url, "Selected planned work")
        all_html = _forecast_view(everyone, rate, budget, repo_url, "All open issues")
    cfo_note = ""
    if cfo_present and not cfo_rows:
        cfo_note = '<p class="source-note">Monthly CFO mart is present and empty.</p>'
    elif not cfo_present:
        cfo_note = '<p class="source-note">Monthly CFO mart was not in this build.</p>'
    health = _health_line(backlog_health(backlog)) if backlog is not None else ""
    body = (
        _switch("forecast", [("selected", "Selected only", True), ("all", "All open issues", False)])
        + _panel("forecast", "selected", selected_html)
        + _panel("forecast", "all", all_html)
        + health
        + cfo_note
        + _note(["fct_planned_work_forecast", "rpt_forecast_summary", "rpt_run_rate", "agg_spend_by_issue"])
    )
    return section(
        "forecast",
        "Forecast: planned work",
        "Planned work is open, non-epic issues with the factory:selected label.",
        body,
    )


def _freshness(ctx, agent_rows, rate):
    stamp = latest_run(agent_rows)
    utc_text, chicago = format_utc_chicago(stamp)
    names = mart_names(ctx.data_dir)
    counts = []
    for name in names:
        _present, rows = load_mart(ctx.data_dir, name)
        counts.append("{} ({})".format(name, len(rows)))
    lines = [
        "Latest run: {} / {}.".format(utc_text or "none", chicago or "none"),
        "Run records in fct_agent_runs: {}.".format(len(agent_rows)),
        "Skipped invalid records: not in the mart export.",
        "Marts: {}.".format(", ".join(counts) if counts else "none"),
        "Build time: {} UTC. Data mode: {}.".format(
            ctx.build_time or "",
            "sample" if ctx.data_mode == "sample" else "live",
        ),
    ]
    if rate and rate.get("as_of_date"):
        lines.append("Report date: {}.".format(rate.get("as_of_date")))
    body = "<ul class=\"fresh\">" + "".join("<li>{}</li>".format(esc(line)) for line in lines) + "</ul>"
    return section("freshness", "Data freshness", "", body + _note(["fct_agent_runs"]))
