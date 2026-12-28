"""USD display helpers for About, Financials, and Data & Architecture."""
from __future__ import annotations

import html
import math

_MISSING = "\u2014"


def _finite(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def exact_usd(value):
    """Full-precision USD text for tooltips (trimmed six-decimal formatting)."""
    number = _finite(value)
    if number is None:
        return _MISSING
    raw = "{:.6f}".format(number).rstrip("0").rstrip(".")
    if "." not in raw:
        raw += ".00"
    elif len(raw.split(".", 1)[1]) < 2:
        raw = "{:.2f}".format(number)
    return "${}".format(raw)


def format_usd_rollup(value):
    """Totals, budgets, forecasts: two decimals; sub-cent values show as <$0.01."""
    number = _finite(value)
    if number is None:
        return _MISSING
    if number > 0 and number < 0.01:
        return "<$0.01"
    return "${:,.2f}".format(number)


def format_usd_unit(value):
    """Per-run and per-PR metrics: four decimals below $1, two at or above."""
    number = _finite(value)
    if number is None:
        return _MISSING
    if abs(number) >= 1.0:
        return "${:,.2f}".format(number)
    return "${:,.4f}".format(number)


def _markup(number, display):
    if number is None:
        return esc(_MISSING)
    exact = exact_usd(number)
    if exact != display:
        return '<span title="{}">{}</span>'.format(
            html.escape(exact, quote=True),
            html.escape(display, quote=True),
        )
    return html.escape(display, quote=True)


def esc(value):
    return html.escape(str(value), quote=True)


def usd_rollup_html(value):
    number = _finite(value)
    display = format_usd_rollup(number) if number is not None else _MISSING
    return _markup(number, display)


def usd_unit_html(value):
    number = _finite(value)
    display = format_usd_unit(number) if number is not None else _MISSING
    return _markup(number, display)