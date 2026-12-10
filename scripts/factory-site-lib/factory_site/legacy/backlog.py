"""Old Backlog page (now the Financials #forecast section). Replaced by #326."""

import json
from pathlib import Path

from .common import esc, placeholder_html, render_table


def _backlog_filter_bar(total):
    pills = (
        ("all", "All"),
        ("high-priority", "High priority"),
        ("high-risk", "High risk"),
        ("unlabeled", "Unlabeled"),
    )
    pill_html = []
    for key, label in pills:
        active = ' is-active' if key == "all" else ""
        pill_html.append(
            '<button type="button" class="filter-pill{}" data-filter="{}" '
            'aria-pressed="{}">{}</button>'.format(
                active,
                esc(key),
                "true" if key == "all" else "false",
                esc(label),
            )
        )
    return (
        '<div class="backlog-filter" id="backlog-filter-bar">'
        '<div class="backlog-filter-row">'
        '<label class="backlog-search-label" for="backlog-search">Search titles</label>'
        '<input type="search" id="backlog-search" class="backlog-search" '
        'placeholder="Filter by title…" autocomplete="off" spellcheck="false">'
        "</div>"
        '<div class="filter-pills" role="group" aria-label="Backlog filters">'
        + "".join(pill_html)
        + "</div>"
        '<div class="backlog-filter-toolbar">'
        '<button type="button" id="backlog-filter-reset" class="btn-secondary">'
        "Reset filters</button>"
        '<p id="backlog-filter-count" class="backlog-filter-count" aria-live="polite">'
        "Showing {} of {} issues</p>".format(esc(total), esc(total))
        + "</div></div>"
    )


PRIORITY_ORDER = {"high": 2, "low": 1, "none": 0}
RISK_ORDER = ("high", "medium", "low", "unlabeled")
STATUS_LABELS = {
    "open": "open",
    "high": "high priority",
    "owner-action": "owner-action",
    "selected": "selected",
}


def _issues_missing_priority_or_risk(issues):
    return sum(
        1
        for i in issues
        if i.get("priority") == "none" or i.get("risk") == "unlabeled"
    )


def _unlabeled_notice(issues):
    unlabeled = _issues_missing_priority_or_risk(issues)
    if unlabeled == 0:
        return ""
    return (
        '<div class="backlog-unlabeled note">'
        "<p><strong>Unlabeled issues:</strong> "
        "{} open issue(s) lack <code>priority:*</code> and/or "
        "<code>risk:*</code> GitHub labels. "
        "In the issue sidebar, add labels such as "
        "<code>priority:high</code>, <code>priority:low</code>, "
        "<code>risk:high</code>, <code>risk:medium</code>, or "
        "<code>risk:low</code> so the priority × risk grid reflects triage.</p>"
        "</div>".format(esc(unlabeled))
    )


def _summary_cards(issues):
    open_count = len(issues)
    high = sum(1 for i in issues if i.get("priority") == "high")
    owner_action = sum(1 for i in issues if i.get("status") == "owner-action")
    selected = sum(1 for i in issues if i.get("status") == "factory:selected")
    unlabeled = _issues_missing_priority_or_risk(issues)
    cards = [
        ("Open", open_count),
        ("High priority", high),
        ("Owner-action", owner_action),
        ("Selected", selected),
    ]
    if unlabeled > 0:
        cards.append(("Unlabeled", unlabeled))
    out = ['<div class="cards">']
    for label, count in cards:
        out.append(
            '<div class="card"><span class="card-label">{}</span>'
            '<span class="card-value">{}</span></div>'.format(esc(label), esc(count))
        )
    out.append("</div>")
    return "\n".join(out)


def _priority_risk_table(issues):
    rows = {risk: {prio: 0 for prio in PRIORITY_ORDER} for risk in RISK_ORDER}
    for i in issues:
        prio = i.get("priority", "none")
        if prio not in PRIORITY_ORDER:
            prio = "none"
        risk = i.get("risk", "unlabeled")
        if risk not in rows:
            risk = "unlabeled"
        rows[risk][prio] += 1
    header = ["Risk \\ Priority", "high", "low", "none"]
    table = [header]
    for risk in RISK_ORDER:
        table.append([risk] + [str(rows[risk][prio]) for prio in PRIORITY_ORDER])
    return render_table(table)


def _epic_list(issues):
    epics = [i for i in issues if i.get("status") == "epic"]
    epics.sort(key=lambda i: (i.get("updatedAt") or "", i.get("number") or 0))
    if not epics:
        return ""
    out = ["<h2>Epics</h2>", "<ul class=\"epics\">"]
    for i in epics:
        title = i.get("title", "")
        done = i.get("done", 0)
        total = i.get("total", 0)
        url = i.get("url", "")
        link = '<a href="{}">{}</a>'.format(esc(url), esc(title)) if url else esc(title)
        out.append("<li>{} — {} / {} done</li>".format(link, esc(done), esc(total)))
    out.append("</ul>")
    return "\n".join(out)


def _issue_table(issues):
    ordered = sorted(
        issues,
        key=lambda i: (i.get("updatedAt") or "", i.get("number") or 0),
        reverse=True,
    )
    ordered = sorted(
        ordered,
        key=lambda i: -PRIORITY_ORDER.get(i.get("priority", "none"), 0),
    )
    header = ["Priority", "Status", "Title"]
    out = [_backlog_filter_bar(len(ordered)), '<table id="backlog-issues-table"><thead><tr>']
    for cell in header:
        out.append("<th>{}</th>".format(esc(cell)))
    out.append("</tr></thead><tbody>")
    for i in ordered:
        title = i.get("title", "")
        url = i.get("url", "")
        link = '<a href="{}">{}</a>'.format(esc(url), esc(title)) if url else esc(title)
        status = STATUS_LABELS.get(i.get("status", "open"), i.get("status", "open"))
        prio = i.get("priority", "none")
        risk = i.get("risk", "unlabeled")
        search_bits = [title, str(i.get("number", "")), status, prio, risk]
        search_blob = " ".join(str(x) for x in search_bits if x).lower()
        out.append(
            '<tr class="backlog-issue-row" data-priority="{}" data-risk="{}" '
            'data-search="{}">'.format(esc(prio), esc(risk), esc(search_blob))
        )
        out.append("<th>{}</th>".format(esc(prio)))
        out.append("<td>{}</td>".format(esc(status)))
        out.append("<td>{}</td>".format(link))
        out.append("</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


def backlog_html(data_dir):
    backlog = Path(data_dir) / "backlog.json"
    if not backlog.is_file():
        return placeholder_html("Backlog")
    try:
        with open(backlog, encoding="utf-8") as fh:
            items = json.load(fh)
    except (ValueError, OSError):
        return placeholder_html("Backlog")
    if not isinstance(items, list):
        return placeholder_html("Backlog")
    issues = [i for i in items if isinstance(i, dict)]
    out = [
        "<h2>Backlog</h2>",
        _summary_cards(issues),
        _unlabeled_notice(issues),
        "<h2>Open issues by priority and risk</h2>",
        _priority_risk_table(issues),
    ]
    epic = _epic_list(issues)
    if epic:
        out.append(epic)
    out.append("<h2>Open issues</h2>")
    out.append(_issue_table(issues))
    return "\n".join(out)
