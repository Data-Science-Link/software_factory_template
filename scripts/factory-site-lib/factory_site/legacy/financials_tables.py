"""Table renderers for the old Financials page. Replaced by #326."""

from .common import esc
from .financials_data import _fmt_fin_currency, _fmt_fin_pct, _issue_key


def _agent_runs_table(rows):
    """Financials agent-runs table with sortable columns and CSV export hook."""
    if not rows:
        return '<p class="note">No agent run records available.</p>'
    valid = [r for r in rows if isinstance(r, dict)]
    if not valid:
        return '<p class="note">No agent run records available.</p>'
    ordered = sorted(
        valid,
        key=lambda r: str(r.get("started_at_utc") or r.get("run_date") or ""),
        reverse=True,
    )
    parts = [
        '<div class="financials-runs-toolbar">',
        '<button type="button" id="financials-export-csv" class="btn-secondary">'
        "Export CSV</button>",
        "</div>",
        '<table id="financials-runs-table" class="sortable-table">',
        "<thead><tr>",
        '<th scope="col" class="sortable" data-sort="date" data-sort-type="date">Date</th>',
        '<th scope="col" class="sortable" data-sort="issue" data-sort-type="number">Issue</th>',
        '<th scope="col" class="sortable" data-sort="model" data-sort-type="text">Model</th>',
        '<th scope="col" class="sortable" data-sort="cost" data-sort-type="number">Cost (USD)</th>',
        "</tr></thead><tbody>",
    ]
    for row in ordered:
        issue = _issue_key(row)
        if issue is None:
            issue = row.get("issue", "")
        model = row.get("model_id") or row.get("model") or ""
        cost = float(row.get("actual_cost_usd", 0) or 0)
        date_raw = row.get("run_date") or str(row.get("started_at_utc") or "")[:10]
        parts.append(
            '<tr data-date="{}" data-issue="{}" data-model="{}" data-cost="{:.6f}">'
            "<td>{}</td><td>#{}</td><td>{}</td><td>${:.4f}</td></tr>".format(
                esc(date_raw),
                esc(issue),
                esc(model),
                cost,
                esc(date_raw),
                esc(issue),
                esc(model),
                cost,
            )
        )
    parts.append("</tbody></table>")
    return "\n".join(parts)


def _render_monthly_cfo_table(rows):
    if not rows:
        return '<p class="note">No monthly CFO mart data available.</p>'
    parts = [
        '<table id="monthly-cfo-table">',
        "<thead><tr>",
        "<th>Month</th><th>Distinct issues</th><th>Avg cost / issue</th>",
        "<th>Pass rate</th><th>Budget used</th>",
        "</tr></thead><tbody>",
    ]
    for row in sorted(rows, key=lambda r: str(r.get("month_start", ""))):
        month = str(row.get("month_start", ""))[:10] or "—"
        parts.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                esc(month),
                esc(row.get("distinct_issues", "—")),
                esc(_fmt_fin_currency(row.get("avg_cost_per_issue_usd"))),
                esc(_fmt_fin_pct(row.get("pass_rate_pct"))),
                esc(_fmt_fin_pct(row.get("budget_used_pct"))),
            )
        )
    parts.append("</tbody></table>")
    return "\n".join(parts)


def _render_model_efficiency_table(rows):
    if not rows:
        return '<p class="note">No model efficiency mart data available.</p>'
    parts = [
        '<table id="model-efficiency-table">',
        "<thead><tr>",
        "<th>Model</th><th>Harness</th><th>Provider</th><th>Runs</th>",
        "<th>Pass rate</th><th>Total cost</th><th>Avg cost</th>",
        "<th>Cost / passed run</th>",
        "</tr></thead><tbody>",
    ]
    sorted_rows = sorted(
        rows,
        key=lambda r: (
            -float(r.get("total_cost_usd") or 0),
            str(r.get("model", "")),
            str(r.get("harness", "")),
        ),
    )
    for row in sorted_rows:
        parts.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
            "<td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
                esc(row.get("model", "—")),
                esc(row.get("harness", "—")),
                esc(row.get("provider", "—")),
                esc(row.get("run_count", "—")),
                esc(_fmt_fin_pct(row.get("pass_rate_pct"))),
                esc(_fmt_fin_currency(row.get("total_cost_usd"))),
                esc(_fmt_fin_currency(row.get("avg_cost_usd"))),
                esc(_fmt_fin_currency(row.get("cost_per_passed_run_usd"))),
            )
        )
    parts.append("</tbody></table>")
    return "\n".join(parts)


def _render_spend_by_work_type_table(rows):
    if not rows:
        return '<p class="note">No spend-by-work-type data available.</p>'
    parts = [
        '<div class="financials-work-type-toolbar">',
        '<button type="button" id="financials-export-work-type-csv" class="btn-secondary">'
        "Export work-type CSV</button>",
        "</div>",
        '<table id="spend-by-work-type-table">',
        "<thead><tr>",
        "<th>Work type</th><th>Runs</th><th>Pass rate</th>",
        "<th>Total cost</th><th>Share of spend</th><th>Avg cost</th>",
        "<th>Tokens (in / cached / out)</th>",
        "</tr></thead><tbody>",
    ]
    sorted_rows = sorted(
        rows,
        key=lambda r: (
            -float(r.get("total_actual_cost_usd") or 0),
            -int(r.get("run_count") or 0),
            str(r.get("work_type", "")),
        ),
    )
    for row in sorted_rows:
        tin = row.get("total_tokens_in")
        tcached = row.get("total_tokens_cached")
        tout = row.get("total_tokens_out")
        tokens_s = "—"
        if tin is not None or tcached is not None or tout is not None:
            tokens_s = "{:,} / {:,} / {:,}".format(
                int(tin or 0),
                int(tcached or 0),
                int(tout or 0),
            )
        wt = row.get("work_type", "—")
        run_count = int(row.get("run_count") or 0)
        pass_rate = row.get("pass_rate_pct")
        pass_attr = "" if pass_rate is None else "{:.4f}".format(float(pass_rate))
        total_cost = float(row.get("total_actual_cost_usd") or 0)
        share = row.get("cost_share_pct")
        share_attr = "" if share is None else "{:.4f}".format(float(share))
        avg_cost = row.get("avg_cost_usd")
        avg_attr = "" if avg_cost is None else "{:.6f}".format(float(avg_cost))
        parts.append(
            '<tr data-work-type="{wt}" data-runs="{runs}" data-pass-rate="{pr}" '
            'data-total-cost="{tc:.6f}" data-share="{sh}" data-avg-cost="{ac}" '
            'data-tokens="{tok}">'
            "<td>{wt_e}</td><td>{runs_e}</td><td>{pass_e}</td>"
            "<td>{tot_e}</td><td>{share_e}</td><td>{avg_e}</td><td>{tok_e}</td></tr>".format(
                wt=esc(wt),
                runs=run_count,
                pr=esc(pass_attr),
                tc=total_cost,
                sh=esc(share_attr),
                ac=esc(avg_attr),
                tok=esc(tokens_s),
                wt_e=esc(wt),
                runs_e=esc(run_count),
                pass_e=esc(_fmt_fin_pct(pass_rate)),
                tot_e=esc(_fmt_fin_currency(total_cost)),
                share_e=esc(_fmt_fin_pct(share)),
                avg_e=esc(_fmt_fin_currency(avg_cost)),
                tok_e=esc(tokens_s),
            )
        )
    parts.append("</tbody></table>")
    return "\n".join(parts)
