"""HTML fragments for the Financials tables, forecast, and health line."""
from __future__ import annotations

from ..charts import hstack_svg
from ..components import callout, esc, pill, svg_figure
from ..currency import format_usd_rollup, format_usd_unit, usd_rollup_html, usd_unit_html
from .financials_data import month_spend, pct, short_model, week_spend


def _link(href, text):
    if not href:
        return esc(text)
    return '<a href="{}">{}</a>'.format(esc(href), esc(text))


def _repo_issue(repo_url, number):
    if not repo_url or number is None:
        return ""
    return "{}/issues/{}".format(repo_url.rstrip("/"), number)


def _repo_pr(repo_url, number):
    if not repo_url or number is None:
        return ""
    return "{}/pull/{}".format(repo_url.rstrip("/"), number)
def _mini_bar(spend, target, cap):
    width = 0.0
    tick = 0.0
    if cap and cap > 0:
        width = max(0.0, min(100.0, float(spend) / cap * 100.0))
        tick = max(0.0, min(100.0, float(target) / cap * 100.0))
    return (
        '<span class="mini" title="Spend against the per-issue target and cap">'
        '<span class="mini-bar" style="width:{width:.1f}%"></span>'
        '<span class="mini-tick" style="left:{tick:.1f}%"></span></span>'
    ).format(width=width, tick=tick)


def _status_pill(spend, target, cap):
    if cap and spend > cap:
        return pill("over cap", "bad"), "bad"
    if target and spend > target:
        return pill("over target", "warn"), "warn"
    return pill("under target", "ok"), "ok"


def _issue_rows(by_issue, prs, titles, repo_url, target, cap):
    pr_by_issue = {}
    for row in prs:
        issue = row.get("issue")
        current = pr_by_issue.get(issue)
        if current is None or float(row.get("spend_usd") or 0) > float(current.get("spend_usd") or 0):
            pr_by_issue[issue] = row
    ordered = [row for row in by_issue if row.get("issue") is not None]
    ordered.sort(key=lambda row: -float(row.get("spend_usd") or 0))
    body = []
    for index, row in enumerate(ordered):
        issue = row["issue"]
        title = titles.get(issue) or "#{}".format(issue)
        pr = pr_by_issue.get(issue)
        pr_html = "—"
        if pr and pr.get("pr") is not None:
            pr_html = _link(_repo_pr(repo_url, pr.get("pr")), "#{}".format(pr.get("pr")))
        spend = float(row.get("spend_usd") or 0)
        status, _tone = _status_pill(spend, target, cap)
        extra = " fin-extra" if index >= 10 else ""
        body.append(
            '<tr class="fin-issue{extra}" data-spend="{spend}" data-issue="{issue}" data-runs="{runs}">'
            "<th>{issue_link}</th><td>{pr}</td><td class=\"num\">{runs}</td>"
            "<td class=\"num\">{spend_txt}</td><td>{bar}</td><td>{status}</td></tr>".format(
                extra=extra,
                spend=spend,
                issue=esc(issue),
                runs=int(row.get("runs") or 0),
                issue_link=_link(_repo_issue(repo_url, issue), "#{} {}".format(issue, title)),
                pr=pr_html,
                spend_txt=usd_rollup_html(spend),
                bar=_mini_bar(spend, target, cap),
                status=status,
            )
        )
    return body, len(ordered)


def _share_segments(rows, label_key, value_key):
    fills = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)"]
    segments = []
    for index, row in enumerate(rows):
        segments.append(
            {
                "label": row.get(label_key) or "",
                "value": float(row.get(value_key) or 0),
                "fill": fills[index % len(fills)],
            }
        )
    return segments


def _work_table(rows):
    parts = [
        '<table id="spend-by-work-type-table"><caption>Spend by Work Type (Coding vs. Review)</caption>',
        "<thead><tr><th>Work type</th><th>Spend</th><th>Runs</th><th>Avg / run</th><th>Pass rate</th></tr></thead><tbody>",
    ]
    for row in rows:
        work = row.get("work_type") or "unknown"
        cost = float(row.get("total_actual_cost_usd") or 0)
        runs = int(row.get("run_count") or 0)
        parts.append(
            '<tr data-work-type="{wt}" data-runs="{runs}" data-pass-rate="{rate}" '
            'data-total-cost="{cost:.6f}" data-share="{share}" data-avg-cost="{avg}" data-tokens="{tokens}">'
            "<th>{wt_txt}</th><td class=\"num\">{money}</td><td class=\"num\">{runs}</td>"
            "<td class=\"num\">{avg_txt}</td><td class=\"num\">{rate_txt}</td></tr>".format(
                wt=esc(work),
                runs=runs,
                rate=esc(row.get("pass_rate_pct")),
                cost=cost,
                share=esc(row.get("cost_share_pct")),
                avg=esc(row.get("avg_cost_usd")),
                tokens=int(row.get("total_tokens_in") or 0) + int(row.get("total_tokens_out") or 0),
                wt_txt=esc(work),
                money=usd_rollup_html(cost),
                avg_txt=usd_unit_html(row.get("avg_cost_usd")),
                rate_txt=esc(pct(row.get("pass_rate_pct"))),
            )
        )
    parts.append("</tbody></table>")
    parts.append(
        '<button type="button" id="financials-export-work-type-csv" class="btn">'
        "Export work-type CSV</button>"
    )
    return "".join(parts)


def _efficiency_table(rows):
    if not rows:
        return ""
    parts = [
        '<table id="model-efficiency-table"><thead><tr>',
        "<th>Model</th><th>Harness</th><th>Provider</th><th>Runs</th>",
        "<th>Pass rate</th><th>Total cost</th><th>Avg cost</th><th>Cost / passed run</th>",
        "</tr></thead><tbody>",
    ]
    for row in rows:
        model = row.get("model") or row.get("model_id") or ""
        parts.append(
            "<tr><th>{}</th><td>{}</td><td>{}</td><td class=\"num\">{}</td>"
            "<td class=\"num\">{}</td><td class=\"num\">{}</td>"
            "<td class=\"num\">{}</td><td class=\"num\">{}</td></tr>".format(
                esc(model),
                esc(row.get("harness") or ""),
                esc(row.get("provider") or ""),
                int(row.get("run_count") or 0),
                esc(pct(row.get("pass_rate_pct"))),
                usd_rollup_html(row.get("total_cost_usd")),
                usd_unit_html(row.get("avg_cost_usd")),
                usd_unit_html(row.get("cost_per_passed_run_usd")),
            )
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def _cfo_table(rows):
    if not rows:
        return ""
    parts = [
        '<table id="monthly-cfo-table"><thead><tr>',
        "<th>Month</th><th>Issues</th><th>Avg / issue</th><th>Pass rate</th><th>Budget used</th>",
        "</tr></thead><tbody>",
    ]
    for row in rows:
        parts.append(
            "<tr><th>{}</th><td class=\"num\">{}</td><td class=\"num\">{}</td>"
            "<td class=\"num\">{}</td><td class=\"num\">{}</td></tr>".format(
                esc(row.get("month_start") or ""),
                esc(row.get("distinct_issues") if row.get("distinct_issues") is not None else "—"),
                usd_unit_html(row.get("avg_cost_per_issue_usd")),
                esc(pct(row.get("pass_rate_pct"))),
                esc(pct(row.get("budget_used_pct"))),
            )
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def _model_table(by_model, efficiency):
    eff = {}
    for row in efficiency:
        eff[row.get("model") or row.get("model_id")] = row
    parts = [
        "<table><caption>Spend by model</caption><thead><tr>",
        "<th>Model</th><th>Spend</th><th>Runs</th><th>Avg / run</th><th>Cache hit</th><th>Gate pass</th>",
        "</tr></thead><tbody>",
    ]
    for row in by_model:
        model_id = row.get("model_id") or ""
        extra = eff.get(model_id) or {}
        runs = int(row.get("runs") or extra.get("run_count") or 0)
        spend = float(row.get("spend_usd") or extra.get("total_cost_usd") or 0)
        avg = extra.get("avg_cost_usd")
        if avg is None and runs:
            avg = spend / runs
        cache = row.get("cache_hit_rate")
        gate = extra.get("pass_rate_pct")
        if gate is None and row.get("gate_pass_rate") is not None:
            gate = float(row.get("gate_pass_rate") or 0) * 100.0
        parts.append(
            "<tr><th title=\"{full}\">{short}</th><td class=\"num\">{spend}</td>"
            "<td class=\"num\">{runs}</td><td class=\"num\">{avg}</td>"
            "<td class=\"num\">{cache}</td><td class=\"num\">{gate}</td></tr>".format(
                full=esc(model_id),
                short=esc(short_model(model_id)),
                spend=usd_rollup_html(spend),
                runs=runs,
                avg=usd_unit_html(avg),
                cache=esc(pct((float(cache) * 100.0) if cache is not None else None)),
                gate=esc(pct(gate)),
            )
        )
    parts.append("</tbody></table>")
    return "".join(parts)


def _forecast_table(rows, repo_url):
    if not rows:
        return ""
    headers = ("Issue", "Priority", "Risk", "Estimate", "Range", "Basis")
    parts = [
        '<div class="table-scroll forecast-scroll"><table class="forecast-table">',
        "<thead><tr>" + "".join("<th>{}</th>".format(esc(name)) for name in headers) + "</tr></thead><tbody>",
    ]
    for row in rows:
        issue = row.get("issue")
        title = row.get("title") or "#{}".format(issue)
        href = row.get("url") or _repo_issue(repo_url, issue)
        if row.get("range_note") == "not enough history":
            range_txt = "not enough history"
        else:
            range_txt = "{} to {}".format(
                format_usd_rollup(row.get("low_usd")),
                format_usd_rollup(row.get("high_usd")),
            )
        cells = [
            ("Issue", _link(href, "#{} {}".format(issue, title)), False),
            ("Priority", esc(row.get("priority") or ""), False),
            ("Risk", esc(row.get("risk") or ""), False),
            ("Estimate", usd_rollup_html(row.get("estimate_usd")), True),
            ("Range", esc(range_txt), True),
            ("Basis", esc(row.get("predicted_basis") or ""), False),
        ]
        parts.append("<tr>")
        for index, (label, html, numeric) in enumerate(cells):
            tag = "th" if index == 0 else "td"
            cls = ' class="num"' if numeric else ""
            parts.append(
                '<{tag}{cls} data-label="{label}">{html}</{tag}>'.format(
                    tag=tag, cls=cls, label=esc(label), html=html
                )
            )
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def _sum_estimates(rows):
    return sum(float(row.get("estimate_usd") or 0) for row in rows)


def _range_text(rows):
    if not rows:
        return "no planned issues"
    if any(row.get("range_note") == "not enough history" for row in rows):
        return "not enough history"
    return "{} to {}".format(
        format_usd_rollup(sum(float(row.get("low_usd") or 0) for row in rows)),
        format_usd_rollup(sum(float(row.get("high_usd") or 0) for row in rows)),
    )


def _verdict(forecast, rate, budget):
    monthly = float(budget.get("monthly_usd") or 0)
    weekly = float(budget.get("weekly_usd") or 0)
    if rate is None or monthly <= 0:
        return "no budget set", None, None
    month_left = monthly - month_spend(rate)
    week_left = (weekly - week_spend(rate)) if weekly > 0 else None
    if forecast <= month_left + 1e-9:
        text = "Planned work fits the monthly budget"
    else:
        text = "Planned work would exceed it by {}".format(format_usd_rollup(forecast - month_left))
    if week_left is not None and forecast > week_left + 1e-9 and forecast <= month_left + 1e-9:
        text += ". It would exceed the remaining weekly budget by {}".format(
            format_usd_rollup(forecast - week_left)
        )
    return text, month_left, week_left


def _forecast_view(rows, rate, budget, repo_url, label):
    total = _sum_estimates(rows)
    text, month_left, _week_left = _verdict(total, rate, budget)
    spent = month_spend(rate) if rate else 0.0
    monthly = float(budget.get("monthly_usd") or 0)
    if month_left is None:
        headroom = 0.0
    else:
        headroom = max(0.0, month_left - total)
    segments = [
        {"label": "Spent so far", "value": spent, "fill": "var(--c1)"},
        {"label": "Planned", "value": total, "fill": "var(--c4)"},
        {"label": "Headroom", "value": headroom, "fill": "var(--c6)"},
    ]
    if monthly > 0 and spent + total > monthly:
        segments[1]["fill"] = "var(--bad)"
    figure = svg_figure(
        label,
        "Spent {}, planned {}, headroom {}.".format(
            format_usd_rollup(spent), format_usd_rollup(total), format_usd_rollup(headroom)
        ),
        hstack_svg(segments),
        label,
    )
    tone = "bad" if text.startswith("Planned work would exceed") else "ok"
    if text == "no budget set":
        tone = "warn"
    return (
        figure
        + callout(tone, text)
        + "<p class=\"fin-num\">Forecast {} (range {}).</p>".format(
            esc(format_usd_rollup(total)), esc(_range_text(rows))
        )
        + _forecast_table(rows, repo_url)
    )


def _health_line(health):
    bits = [
        "{} open".format(health["open"]),
        "{} high priority".format(health["high"]),
        "{} owner action".format(health["owner"]),
    ]
    if health["unlabeled"]:
        bits.append("{} unlabeled".format(health["unlabeled"]))
    epic_bits = []
    for epic in health["epics"]:
        epic_bits.append(
            "{} {}/{} done".format(
                epic.get("title") or "Epic",
                epic.get("done", 0),
                epic.get("total", 0),
            )
        )
    text = "Backlog health: " + ", ".join(bits)
    if epic_bits:
        text += ". Epic progress: " + "; ".join(epic_bits)
    return '<p class="health">{}</p>'.format(esc(text))

