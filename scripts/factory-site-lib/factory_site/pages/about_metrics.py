"""Mart numbers and price chips for the About page.

Measured dollars come from normalized mart JSON. budget.yml fills a budget
key only when the marts do not already carry it. Nothing here invents a figure.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from ..components import pill
from ..currency import format_usd_rollup, format_usd_unit

_BUDGET_KEYS = ("weekly_usd", "monthly_usd", "issue_target_usd", "issue_cap_usd")
_MARTS = (
    "fct_agent_runs",
    "agg_spend_by_model",
    "rpt_issue_target_compliance",
    "rpt_run_rate",
    "agg_spend_weekly",
    "rpt_production_line",
)


def as_float(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def money(value, *, unit=False):
    return format_usd_unit(value) if unit else format_usd_rollup(value)


def percent(share):
    pct = float(share) * 100.0
    if abs(pct - round(pct)) < 1e-9:
        return "{}%".format(int(round(pct)))
    return "{:.1f}%".format(pct)


def _read_rows(path):
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict) and isinstance(data.get("rows"), list):
        rows = data["rows"]
    else:
        return None
    return [row for row in rows if isinstance(row, dict)]


def load_marts(data_dir):
    """Read normalized site-data marts. Missing files stay None, not zeros."""
    found = {}
    if not data_dir:
        return found
    directory = Path(data_dir) / "marts"
    if not directory.is_dir():
        return found
    for name in _MARTS:
        found[name] = _read_rows(directory / "{}.json".format(name))
    return found


def production_line_summary(marts):
    """Single-row mart from opencode-run-quality production_line_report."""
    rows = marts.get("rpt_production_line") or []
    if not rows:
        return None
    row = rows[0]
    if not isinstance(row, dict):
        return None
    mergeable = as_float(row.get("mergeable_pr_rate"))
    median_cost = as_float(row.get("median_cost_merged_issue_usd"))
    stay = as_float(row.get("stay_merged_rate"))
    if mergeable is None and median_cost is None and stay is None:
        return None
    return {
        "mergeable_rate": mergeable,
        "median_merged_cost": median_cost,
        "stay_merged_rate": stay,
        "rolling_window": row.get("rolling_window"),
    }


def proof_metrics(marts):
    """Spend and run count from the run ledger.

    rpt_run_rate is month-to-date pacing, so it is not "spent to date".
    The compliance share counts issue rows only. The null summary row is
    not another issue.
    """
    runs = marts.get("fct_agent_runs") or []
    by_model = marts.get("agg_spend_by_model") or []
    if runs:
        spend = 0.0
        for row in runs:
            amount = as_float(row.get("actual_cost_usd"))
            if amount is not None:
                spend += amount
        count = len(runs)
    elif by_model:
        spend = 0.0
        count = 0.0
        for row in by_model:
            amount = as_float(row.get("spend_usd"))
            if amount is not None:
                spend += amount
            runs_here = as_float(row.get("runs"))
            if runs_here is not None:
                count += runs_here
        count = int(count) if float(count).is_integer() else count
    else:
        return None
    if not count:
        return None
    issues = []
    for row in marts.get("rpt_issue_target_compliance") or []:
        if row.get("issue") is None:
            continue
        issues.append(row)
    share = None
    target = None
    if issues:
        under = 0
        for row in issues:
            if row.get("under_target") is True or row.get("under_target") == "true":
                under += 1
        share = under / len(issues)
        target = as_float(issues[0].get("issue_target_usd"))
    return {
        "spend": spend,
        "runs": count,
        "avg": spend / float(count),
        "share": share,
        "target": target,
        "issues": len(issues),
        "under": under if issues else 0,
    }


def read_budget(repo_root):
    path = Path(repo_root) / "factory" / "budget.yml"
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    if not isinstance(data, dict):
        return {}
    figures = {}
    for key in _BUDGET_KEYS:
        number = as_float(data.get(key))
        if number is not None:
            figures[key] = number
    return figures


def budget_figures(marts, repo_root):
    """Mart fields win. budget.yml fills only keys the marts do not carry."""
    figures = {}
    for row in marts.get("rpt_issue_target_compliance") or []:
        if "issue_target_usd" not in figures:
            number = as_float(row.get("issue_target_usd"))
            if number is not None:
                figures["issue_target_usd"] = number
        if "issue_cap_usd" not in figures:
            number = as_float(row.get("issue_cap_usd"))
            if number is not None:
                figures["issue_cap_usd"] = number
    weekly = marts.get("agg_spend_weekly") or []
    if weekly:
        number = as_float(weekly[0].get("budget_usd"))
        if number is not None:
            figures["weekly_usd"] = number
    rate = marts.get("rpt_run_rate") or []
    if rate:
        number = as_float(rate[0].get("deepinfra_budget_usd"))
        if number is not None:
            figures["monthly_usd"] = number
    for key, number in read_budget(repo_root).items():
        figures.setdefault(key, number)
    return figures


def budget_line(figures):
    if not figures or any(key not in figures for key in _BUDGET_KEYS):
        return ""
    return "Budget: {weekly}/week, {monthly}/month; per-issue target {target}, cap {cap}".format(
        weekly=money(figures["weekly_usd"]),
        monthly=money(figures["monthly_usd"]),
        target=money(figures["issue_target_usd"]),
        cap=money(figures["issue_cap_usd"]),
    )


def icon_svg(name):
    paths = {
        "cost": '<circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M12 8v8M9.5 10.2c.6-.8 1.4-1.1 2.5-1.1 1.4 0 2.3.7 2.3 1.7S13.4 12.4 12 12.4s-2.4.6-2.4 1.7 1 1.8 2.4 1.8c1.1 0 1.9-.3 2.5-1" fill="none" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round"/>',
        "parallel": '<path d="M5 7h14M5 12h14M5 17h14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="9" cy="7" r="1.4" fill="var(--accent)"/><circle cx="14" cy="12" r="1.4" fill="var(--accent)"/><circle cx="11" cy="17" r="1.4" fill="var(--accent)"/>',
        "cloud": '<path d="M7 17h10a3.5 3.5 0 0 0 .4-7 5 5 0 0 0-9.6-1.2A3.2 3.2 0 0 0 7 17z" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M9 17v2M15 17v2" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round"/>',
        "control": '<path d="M5 8h14M5 12h14M5 16h14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/><circle cx="9" cy="8" r="1.6" fill="var(--accent)"/><circle cx="15" cy="12" r="1.6" fill="var(--accent)"/><circle cx="11" cy="16" r="1.6" fill="var(--accent)"/>',
        "owner": '<circle cx="12" cy="9" r="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M6.5 18.5a5.5 5.5 0 0 1 11 0" fill="none" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round"/>',
        "manager": '<rect x="4" y="5" width="16" height="12" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M8 17v2M16 17v2M8 9h4M8 12h8" stroke="var(--accent)" stroke-width="1.6" stroke-linecap="round"/>',
        "workers": '<rect x="3" y="4" width="7" height="7" rx="1.4" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="14" y="4" width="7" height="7" rx="1.4" fill="none" stroke="currentColor" stroke-width="1.6"/><rect x="8.5" y="13" width="7" height="7" rx="1.4" fill="none" stroke="var(--accent)" stroke-width="1.6"/>',
        "gates": '<path d="M6 4h12v7a6 6 0 0 1-12 0V4z" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M9 11.2l2 2 4-4.2" fill="none" stroke="var(--accent)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>',
    }
    body = paths.get(name) or paths["control"]
    return (
        '<svg class="about-icon" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">'
        "{body}</svg>"
    ).format(body=body)


def model_chips(models_data):
    models = []
    if isinstance(models_data, dict):
        raw = models_data.get("models") or []
        if isinstance(raw, list):
            models = [item for item in raw if isinstance(item, dict) and item.get("id")]
    parts = []
    for model in models:
        bits = [str(model.get("id"))]
        prices = []
        for key, label in (
            ("price_in_per_mtok", "in"),
            ("price_cached_per_mtok", "cached"),
            ("price_out_per_mtok", "out"),
        ):
            number = as_float(model.get(key))
            if number is not None:
                prices.append("{} {}".format(money(number, unit=True), label))
        if prices:
            bits.append(" · ".join(prices))
            bits.append("per million tokens")
        parts.append(pill(" ".join(bits)))
    if not parts:
        return ""
    return '<p class="chips">{}</p>'.format("".join(parts))
