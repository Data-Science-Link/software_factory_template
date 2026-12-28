"""Cloud factory spend versus a local AI rig.

Cloud dollars and hours come from mart rows. Hardware price, watts,
electricity, and parallel streams are assumptions. Payback for one rig is

    hours = hardware / (cloud $ per hour - watts / 1000 * $ per kWh)

when the cloud rate is higher than electricity. Streams multiply the
hardware you would buy, or the queue, and do not change that per-rig payback.
"""
from __future__ import annotations

from ..currency import format_usd_rollup, format_usd_unit
from .financials_data import load_mart

PRESETS = (
    {"id": "workstation", "label": "Workstation", "hardware_usd": 2500.0, "watts": 250.0},
    {"id": "studio", "label": "Mac Studio / pro rig", "hardware_usd": 5000.0, "watts": 350.0},
    {"id": "multigpu", "label": "Multi-GPU box", "hardware_usd": 8000.0, "watts": 700.0},
)
DEFAULT_PRESET_ID = "workstation"
DEFAULT_USD_PER_KWH = 0.16
DEFAULT_STREAMS = 4
MAX_STREAMS = 8
HOURS_PER_YEAR = 8760.0


def _num(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _clamp_assumptions(hardware_usd, watts, usd_per_kwh, streams):
    hardware = _num(hardware_usd)
    power = _num(watts)
    price = _num(usd_per_kwh)
    count = _num(streams)
    hardware = 0.0 if hardware is None or hardware < 0 else hardware
    power = 0.0 if power is None or power < 0 else power
    price = 0.0 if price is None or price < 0 else price
    if count is None:
        count = 1
    count = int(count)
    if count < 1:
        count = 1
    if count > MAX_STREAMS:
        count = MAX_STREAMS
    return hardware, power, price, count


def default_preset():
    for preset in PRESETS:
        if preset["id"] == DEFAULT_PRESET_ID:
            return preset
    return PRESETS[0]


def cloud_anchor(runs, prs, monthly, rate_row=None):
    """Measured cloud figures. Missing inputs stay None or zero, never invented."""
    spend = 0.0
    duration_s = 0.0
    saw_duration = False
    run_count = 0
    for row in runs or []:
        if not isinstance(row, dict):
            continue
        run_count += 1
        cost = _num(row.get("actual_cost_usd"))
        if cost is not None and cost >= 0:
            spend += cost
        dur = _num(row.get("duration_s"))
        if dur is not None and dur > 0:
            duration_s += dur
            saw_duration = True
    pr_spend = 0.0
    pr_ids = set()
    for row in prs or []:
        if not isinstance(row, dict):
            continue
        amount = _num(row.get("spend_usd"))
        if amount is not None and amount >= 0:
            pr_spend += amount
        if amount is not None and amount > 0 and row.get("pr") is not None:
            pr_ids.add(row.get("pr"))
    pr_count = len(pr_ids)
    month_spend = 0.0
    months = 0
    for row in monthly or []:
        if not isinstance(row, dict):
            continue
        runs_n = _num(row.get("runs")) or 0
        amount = _num(row.get("spend_usd")) or 0
        if amount < 0:
            amount = 0
        if runs_n > 0 or amount > 0:
            months += 1
            month_spend += amount
    duration_hours = (duration_s / 3600.0) if saw_duration else None
    cost_per_hour = (spend / duration_hours) if duration_hours and spend > 0 else None
    cost_per_pr = (pr_spend / pr_count) if pr_count and pr_spend > 0 else None
    monthly_avg = (month_spend / months) if months else 0.0
    mtd = None
    fixed = None
    if isinstance(rate_row, dict):
        mtd = _num(rate_row.get("mtd_variable_usd"))
        fixed = _num(rate_row.get("fixed_costs_month_usd"))
    zero = spend <= 0 and pr_spend <= 0 and month_spend <= 0 and (mtd is None or mtd <= 0)
    return {
        "run_count": run_count,
        "spend_usd": spend,
        "duration_hours": duration_hours,
        "cost_per_hour": cost_per_hour,
        "pr_count": pr_count,
        "pr_spend_usd": pr_spend,
        "cost_per_pr": cost_per_pr,
        "monthly_spend_usd": monthly_avg,
        "months_with_runs": months,
        "mtd_variable_usd": mtd,
        "fixed_monthly_usd": fixed,
        "zero_spend": zero,
    }


def cloud_anchor_from_dir(data_dir):
    if not data_dir:
        return cloud_anchor([], [], [], None)
    _present, runs = load_mart(data_dir, "fct_agent_runs")
    _present, prs = load_mart(data_dir, "agg_spend_by_pr")
    _present, monthly = load_mart(data_dir, "agg_spend_monthly")
    _present, rate_rows = load_mart(data_dir, "rpt_run_rate")
    rate = rate_rows[0] if rate_rows else None
    return cloud_anchor(runs, prs, monthly, rate)


def evaluate(anchor, hardware_usd, watts, usd_per_kwh, streams=1):
    """One-rig payback. `streams` only changes the parallel hardware and queue."""
    hardware, watts, usd_per_kwh, streams = _clamp_assumptions(
        hardware_usd, watts, usd_per_kwh, streams
    )
    power = (watts / 1000.0) * usd_per_kwh
    rate = anchor.get("cost_per_hour") if anchor else None
    per_pr = anchor.get("cost_per_pr") if anchor else None
    monthly = anchor.get("monthly_spend_usd") if anchor else 0
    zero = bool(anchor and anchor.get("zero_spend"))
    result = {
        "status": "zero",
        "hardware_usd": hardware,
        "watts": watts,
        "usd_per_kwh": usd_per_kwh,
        "streams": streams,
        "power_usd_per_hour": power,
        "cloud_usd_per_hour": rate,
        "break_even_hours": None,
        "cloud_dollars": None,
        "equivalent_prs": None,
        "equivalent_months": None,
        "hardware_only_prs": None,
        "parallel_capital_usd": hardware * streams,
        "serial_slowdown": streams,
    }
    if zero or anchor is None:
        result["status"] = "zero"
        return result
    if not rate or rate <= 0:
        result["status"] = "no_duration"
        if per_pr:
            result["hardware_only_prs"] = hardware / per_pr
        if monthly:
            result["equivalent_months"] = hardware / monthly
        return result
    savings = rate - power
    if savings <= 0:
        result["status"] = "never"
        return result
    hours = hardware / savings
    dollars = rate * hours
    result["status"] = "hours"
    result["break_even_hours"] = hours
    result["cloud_dollars"] = dollars
    if per_pr:
        result["equivalent_prs"] = dollars / per_pr
    if monthly:
        result["equivalent_months"] = dollars / monthly
    return result


def format_hours(hours):
    if hours is None:
        return "—"
    if hours >= 100:
        return "{:,.0f} hours".format(hours)
    if hours >= 10:
        return "{:,.1f} hours".format(hours)
    return "{:,.2f} hours".format(hours)


def continuous_phrase(hours):
    if hours is None or hours <= 0:
        return ""
    years = hours / HOURS_PER_YEAR
    if years >= 100:
        return "{:,.0f} years continuous".format(years)
    if years >= 1:
        return "{:,.1f} years continuous".format(years)
    days = hours / 24.0
    if days >= 2:
        return "{:,.0f} days continuous".format(days)
    return ""


def format_count(value, singular, plural):
    if value is None:
        return "—"
    if value >= 100:
        rendered = "{:,.0f}".format(value)
    elif value >= 10:
        rendered = "{:,.1f}".format(value)
    else:
        rendered = "{:,.2f}".format(value)
    unit = singular if abs(value - 1) < 1e-9 else plural
    return "{} {}".format(rendered, unit)


def money_or_zero(value, *, unit=False):
    if value is None:
        return "—"
    if value == 0:
        return "$0.00"
    return format_usd_unit(value) if unit else format_usd_rollup(value)


def meter_widths(rate, power):
    if not rate or rate <= 0:
        return 0.0, 0.0
    scale = max(rate, power or 0.0, 1e-9)
    def width(value):
        return max(0.0, min(100.0, 100.0 * (value or 0.0) / scale))
    return width(rate), width(power)


