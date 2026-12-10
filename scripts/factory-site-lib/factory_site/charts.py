#!/usr/bin/env python3
"""Generate inline SVG charts for the Financials tab with no JS and no chart library."""

import datetime
import html


def esc(value):
    """Escape text for HTML."""
    return html.escape(str(value), quote=True)


def _parse_as_of(as_of_date):
    if isinstance(as_of_date, datetime.datetime):
        return as_of_date.date()
    if isinstance(as_of_date, datetime.date):
        return as_of_date
    if isinstance(as_of_date, str) and as_of_date.strip():
        try:
            return datetime.date.fromisoformat(as_of_date[:10])
        except ValueError:
            pass
    return datetime.date(2026, 11, 11)


def last_n_iso_weeks(as_of_date, n=12):
    """Return (iso_year, iso_week) for the last n ISO weeks ending at as_of's week."""
    as_of = _parse_as_of(as_of_date)
    y, w, _ = as_of.isocalendar()
    anchor = datetime.datetime.fromisocalendar(y, w, 1).date()
    weeks = []
    d = anchor
    for _ in range(n):
        iso_y, iso_w, _ = d.isocalendar()
        weeks.append((iso_y, iso_w))
        d -= datetime.timedelta(days=7)
    weeks.reverse()
    return weeks


def last_n_months(as_of_date, n=6):
    """Return YYYY-MM strings for the last n calendar months ending at as_of."""
    as_of = _parse_as_of(as_of_date)
    y, m = as_of.year, as_of.month
    months = []
    for _ in range(n):
        months.append(f"{y:04d}-{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()
    return months


def normalize_weekly_series(weekly_data, as_of_date, n=12):
    """Merge raw weekly mart rows into n ISO weeks (stable order, zero-filled)."""
    spend_by_week = {}
    for item in weekly_data:
        if not isinstance(item, dict):
            continue
        try:
            key = (int(item["iso_year"]), int(item["iso_week"]))
        except (KeyError, TypeError, ValueError):
            continue
        spend = float(item.get("spend_usd", 0) or 0)
        spend_by_week[key] = spend_by_week.get(key, 0.0) + spend

    series = []
    for iso_y, iso_w in last_n_iso_weeks(as_of_date, n):
        label = f"{iso_y}-W{iso_w:02d}"
        spend = spend_by_week.get((iso_y, iso_w), 0.0)
        series.append({"label": label, "spend_usd": spend, "iso_year": iso_y, "iso_week": iso_w})
    return series


def normalize_monthly_series(monthly_data, as_of_date, n=6):
    """Merge raw monthly mart rows into n calendar months (stable order, zero-filled)."""
    spend_by_month = {}
    for item in monthly_data:
        if not isinstance(item, dict):
            continue
        month_start = item.get("month_start_utc") or item.get("month_start") or ""
        if len(month_start) < 7:
            continue
        key = month_start[:7]
        spend = float(item.get("spend_usd", 0) or 0)
        spend_by_month[key] = spend_by_month.get(key, 0.0) + spend

    series = []
    for month_key in last_n_months(as_of_date, n):
        spend = spend_by_month.get(month_key, 0.0)
        series.append({"label": month_key, "spend_usd": spend})
    return series


def _budget_label(budget_usd):
    if budget_usd <= 0:
        return "no budget set"
    return f"Budget: ${budget_usd:.2f}"


def svg_chart_weekly(weekly_data, weekly_budget_usd, as_of_date=None):
    """Generate an inline SVG bar chart of weekly spend vs budget (last 12 ISO weeks)."""
    if as_of_date is None:
        as_of_date = datetime.date(2026, 11, 11)

    series = normalize_weekly_series(weekly_data or [], as_of_date, n=12)
    if not series:
        return '<p>No weekly data available.</p>', '<p>No weekly data available.</p>'

    weeks = [row["label"] for row in series]
    spend_values = [row["spend_usd"] for row in series]
    budget_values = [weekly_budget_usd] * len(series)

    max_spend = max(spend_values) if spend_values else 0
    max_budget = weekly_budget_usd if weekly_budget_usd > 0 else 0
    chart_max = max(max_spend, max_budget, 0.01)

    bar_width = 30
    bar_gap = 10
    chart_height = 200
    chart_width = len(weeks) * (bar_width + bar_gap) + bar_gap

    svg_parts = [
        f'<svg viewBox="0 0 {chart_width} {chart_height}" '
        f'width="{chart_width}" height="{chart_height}">',
        "<style>",
        ".bar { fill: #4CAF50; }",
        ".bar-over { fill: #F44336; }",
        ".budget-line { stroke: #2196F3; stroke-width: 2; stroke-dasharray: 4 2; }",
        ".axis-label { font-size: 10px; fill: #333; text-anchor: middle; }",
        ".budget-label { font-size: 10px; fill: #2196F3; text-anchor: start; }",
        "</style>",
    ]

    for i, (spend, budget, week_label) in enumerate(zip(spend_values, budget_values, weeks)):
        x = bar_gap + i * (bar_width + bar_gap)
        bar_height = (spend / chart_max) * (chart_height - 40)
        y = chart_height - 20 - bar_height
        bar_class = "bar-over" if weekly_budget_usd > 0 and spend > weekly_budget_usd else "bar"
        svg_parts.append(
            f'<rect x="{x}" y="{y}" width="{bar_width}" height="{bar_height}" '
            f'class="{bar_class}" />'
        )
        label_y = chart_height - 5
        svg_parts.append(
            f'<text x="{x + bar_width/2}" y="{label_y}" class="axis-label">{esc(week_label)}</text>'
        )

    if weekly_budget_usd > 0:
        budget_y = chart_height - 20 - (weekly_budget_usd / chart_max) * (chart_height - 40)
        svg_parts.append(
            f'<line x1="{bar_gap}" y1="{budget_y}" x2="{chart_width - bar_gap}" y2="{budget_y}" '
            f'class="budget-line" />'
        )
        svg_parts.append(
            f'<text x="{chart_width - bar_gap}" y="{budget_y - 5}" class="budget-label">'
            f"{esc(_budget_label(weekly_budget_usd))}</text>"
        )

    svg_parts.append("</svg>")

    table_parts = [
        "<table><thead><tr><th>Week</th><th>Spend</th><th>Budget</th><th>Status</th>"
        "</tr></thead><tbody>"
    ]
    budget_cell = "no budget set" if weekly_budget_usd <= 0 else f"${weekly_budget_usd:.2f}"
    for spend, week_label in zip(spend_values, weeks):
        if weekly_budget_usd <= 0:
            status = "—"
        else:
            status = "Over" if spend > weekly_budget_usd else "Under"
        table_parts.append(
            f"<tr><td>{esc(week_label)}</td><td>${spend:.4f}</td>"
            f"<td>{esc(budget_cell)}</td><td>{status}</td></tr>"
        )
    table_parts.append("</tbody></table>")

    return "\n".join(svg_parts), "\n".join(table_parts)


def svg_chart_monthly(monthly_data, monthly_budget_usd, as_of_date=None):
    """Generate an inline SVG bar chart of monthly spend vs budget (last 6 months)."""
    if as_of_date is None:
        as_of_date = datetime.date(2026, 11, 11)

    series = normalize_monthly_series(monthly_data or [], as_of_date, n=6)
    if not series:
        return '<p>No monthly data available.</p>', '<p>No monthly data available.</p>'

    months = [row["label"] for row in series]
    spend_values = [row["spend_usd"] for row in series]
    budget_values = [monthly_budget_usd] * len(series)

    max_spend = max(spend_values) if spend_values else 0
    max_budget = monthly_budget_usd if monthly_budget_usd > 0 else 0
    chart_max = max(max_spend, max_budget, 0.01)

    bar_width = 40
    bar_gap = 15
    chart_height = 200
    chart_width = len(months) * (bar_width + bar_gap) + bar_gap

    svg_parts = [
        f'<svg viewBox="0 0 {chart_width} {chart_height}" '
        f'width="{chart_width}" height="{chart_height}">',
        "<style>",
        ".bar { fill: #4CAF50; }",
        ".bar-over { fill: #F44336; }",
        ".budget-line { stroke: #2196F3; stroke-width: 2; stroke-dasharray: 4 2; }",
        ".axis-label { font-size: 10px; fill: #333; text-anchor: middle; }",
        ".budget-label { font-size: 10px; fill: #2196F3; text-anchor: start; }",
        "</style>",
    ]

    for i, (spend, budget, month_label) in enumerate(zip(spend_values, budget_values, months)):
        x = bar_gap + i * (bar_width + bar_gap)
        bar_height = (spend / chart_max) * (chart_height - 40)
        y = chart_height - 20 - bar_height
        bar_class = "bar-over" if monthly_budget_usd > 0 and spend > monthly_budget_usd else "bar"
        svg_parts.append(
            f'<rect x="{x}" y="{y}" width="{bar_width}" height="{bar_height}" '
            f'class="{bar_class}" />'
        )
        label_y = chart_height - 5
        svg_parts.append(
            f'<text x="{x + bar_width/2}" y="{label_y}" class="axis-label">{esc(month_label)}</text>'
        )

    if monthly_budget_usd > 0:
        budget_y = chart_height - 20 - (monthly_budget_usd / chart_max) * (chart_height - 40)
        svg_parts.append(
            f'<line x1="{bar_gap}" y1="{budget_y}" x2="{chart_width - bar_gap}" y2="{budget_y}" '
            f'class="budget-line" />'
        )
        svg_parts.append(
            f'<text x="{chart_width - bar_gap}" y="{budget_y - 5}" class="budget-label">'
            f"{esc(_budget_label(monthly_budget_usd))}</text>"
        )

    svg_parts.append("</svg>")

    table_parts = [
        "<table><thead><tr><th>Month</th><th>Spend</th><th>Budget</th><th>Status</th>"
        "</tr></thead><tbody>"
    ]
    budget_cell = "no budget set" if monthly_budget_usd <= 0 else f"${monthly_budget_usd:.2f}"
    for spend, month_label in zip(spend_values, months):
        if monthly_budget_usd <= 0:
            status = "—"
        else:
            status = "Over" if spend > monthly_budget_usd else "Under"
        table_parts.append(
            f"<tr><td>{esc(month_label)}</td><td>${spend:.4f}</td>"
            f"<td>{esc(budget_cell)}</td><td>{status}</td></tr>"
        )
    table_parts.append("</tbody></table>")

    return "\n".join(svg_parts), "\n".join(table_parts)


def _svg_open(width, height):
    return (
        '<svg class="fin-chart" viewBox="0 0 {w} {h}" width="100%" '
        'preserveAspectRatio="xMidYMid meet">'
    ).format(w=width, h=height)


def combo_svg(series, budget):
    """Bar series with a dashed budget line. Over-budget bars are labeled."""
    count = len(series)
    if count == 0:
        return ""
    width, height = 640, 220
    pad_l, pad_r, pad_b, pad_t = 12, 12, 32, 18
    inner_w = width - pad_l - pad_r
    inner_h = height - pad_b - pad_t
    slot = inner_w / count
    bar_w = slot * 0.62
    spends = [float(row.get("spend_usd") or 0) for row in series]
    chart_max = max(max(spends), budget if budget and budget > 0 else 0, 0.01)
    parts = [_svg_open(width, height)]
    if budget and budget > 0:
        y_line = pad_t + inner_h - (budget / chart_max) * inner_h
        parts.append(
            '<line class="budget-line" x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" '
            'stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="4 2"/>'.format(
                x1=pad_l, x2=width - pad_r, y="{:.2f}".format(y_line)
            )
        )
    for index, (row, spend) in enumerate(zip(series, spends)):
        bar_h = (spend / chart_max) * inner_h
        x = pad_l + index * slot + (slot - bar_w) / 2
        y = pad_t + inner_h - bar_h
        over = bool(budget and budget > 0 and spend > budget)
        css = "bar-over" if over else "bar"
        fill = "var(--bad)" if over else "var(--c1)"
        label = str(row.get("label") or "")
        parts.append(
            '<rect class="{css}" x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
            'fill="{fill}"><title>{title}</title></rect>'.format(
                css=css, x=x, y=y, w=bar_w, h=max(bar_h, 0.0), fill=fill,
                title=esc("{} {}".format(label, spend)),
            )
        )
        if over:
            parts.append(
                '<text class="over-label" x="{x:.2f}" y="{y:.2f}" fill="var(--bad)" '
                'font-size="11">over</text>'.format(x=x, y=max(y - 3, 11))
            )
        short = label[-6:] if len(label) > 7 else label
        parts.append(
            '<text x="{x:.2f}" y="{y}" text-anchor="middle" fill="var(--muted)" '
            'font-size="9">{label}</text>'.format(
                x=x + bar_w / 2, y=height - 8, label=esc(short)
            )
        )
    parts.append("</svg>")
    return "".join(parts)


def hstack_svg(segments):
    """One horizontal stacked bar. segments: label, value, fill."""
    total = sum(max(float(seg.get("value") or 0), 0.0) for seg in segments)
    width, height = 640, 36
    parts = [_svg_open(width, height)]
    if total <= 0:
        parts.append('<rect x="0" y="8" width="640" height="20" fill="var(--surface-2)"/>')
        parts.append("</svg>")
        return "".join(parts)
    cursor = 0.0
    for seg in segments:
        value = max(float(seg.get("value") or 0), 0.0)
        if value <= 0:
            continue
        span = width * value / total
        parts.append(
            '<rect x="{x:.2f}" y="8" width="{w:.2f}" height="20" fill="{fill}">'
            "<title>{title}</title></rect>".format(
                x=cursor, w=span, fill=seg.get("fill") or "var(--c1)",
                title=esc("{} {}".format(seg.get("label") or "", value)),
            )
        )
        cursor += span
    parts.append("</svg>")
    return "".join(parts)


def _axis_money(value):
    number = abs(float(value))
    if number >= 1:
        return "${:,.2f}".format(float(value))
    return "${:,.4f}".format(float(value))


def scatter_svg(points, x_name="Predicted", y_name="Actual", series_name="Pull request"):
    """Predicted (x) vs actual (y). Needs two points; otherwise the caller explains why."""
    if len(points) < 2:
        return ""
    width, height = 560, 300
    pad_l, pad_r, pad_t, pad_b = 92, 20, 28, 52
    xs = [float(p["x"]) for p in points]
    ys = [float(p["y"]) for p in points]
    peak = max(max(xs), max(ys), 0.01)
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b
    parts = [_svg_open(width, height)]

    def cx(value):
        return pad_l + (value / peak) * plot_w

    def cy(value):
        return pad_t + plot_h - (value / peak) * plot_h

    parts.append(
        '<line class="axis" x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="var(--border)"/>'
        '<line class="axis" x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="var(--border)"/>'.format(
            x1="{:.1f}".format(pad_l), x2="{:.1f}".format(pad_l + plot_w),
            y="{:.1f}".format(pad_t + plot_h),
            x="{:.1f}".format(pad_l),
            y1="{:.1f}".format(pad_t), y2="{:.1f}".format(pad_t + plot_h),
        )
    )
    for fraction in (0.0, 0.5, 1.0):
        value = peak * fraction
        parts.append(
            '<text class="tick" x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{label}</text>'
            '<text class="tick" x="{yx:.1f}" y="{yy:.1f}" text-anchor="end">{label}</text>'.format(
                x=cx(value), y=pad_t + plot_h + 16, yx=pad_l - 8, yy=cy(value) + 4,
                label=esc(_axis_money(value)),
            )
        )
    y_label_x = 16
    y_label_y = pad_t + plot_h / 2
    parts.append(
        '<text class="axis-label" x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{name}</text>'
        '<text class="axis-label" x="{yx:.1f}" y="{yy:.1f}" text-anchor="middle" '
        'transform="rotate(-90 {yx:.1f} {yy:.1f})">{yname}</text>'.format(
            x=pad_l + plot_w / 2, y=height - 8, name=esc(x_name),
            yx=y_label_x, yy=y_label_y, yname=esc(y_name),
        )
    )
    parts.append(
        '<line class="budget-line" x1="{a:.1f}" y1="{b:.1f}" x2="{c:.1f}" y2="{d:.1f}" '
        'stroke="var(--muted)" stroke-dasharray="4 3" stroke-width="1.5"/>'.format(
            a=cx(0), b=cy(0), c=cx(peak), d=cy(peak),
        )
    )
    for point in points:
        parts.append(
            '<circle class="dot" cx="{x:.1f}" cy="{y:.1f}" r="5" fill="var(--c2)" '
            'stroke="var(--surface)" stroke-width="1.5">'
            "<title>{title}</title></circle>".format(
                x=cx(float(point["x"])), y=cy(float(point["y"])),
                title=esc(point.get("label") or ""),
            )
        )
    legend_x = pad_l + 12
    legend_y = pad_t + 22
    parts.append(
        '<line class="budget-line" x1="{x:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
        'stroke="var(--muted)" stroke-dasharray="4 3" stroke-width="1.5"/>'
        '<text class="legend-text" x="{tx:.1f}" y="{ty:.1f}">Perfect prediction</text>'
        '<circle class="dot" cx="{dx:.1f}" cy="{dy:.1f}" r="4" fill="var(--c2)"/>'
        '<text class="legend-text" x="{sx:.1f}" y="{sy:.1f}">{series}</text>'.format(
            x=legend_x, x2=legend_x + 22, y=legend_y,
            tx=legend_x + 28, ty=legend_y + 4,
            dx=legend_x + 148, dy=legend_y,
            sx=legend_x + 158, sy=legend_y + 4,
            series=esc(series_name),
        )
    )
    parts.append("</svg>")
    return "".join(parts)


def sparkline_svg(values):
    clean = [float(v) for v in values]
    if not clean:
        return ""
    width, height = 120, 32
    low, high = min(clean), max(clean)
    span = high - low or 1.0
    step = width / max(len(clean) - 1, 1)
    coords = []
    for index, value in enumerate(clean):
        x = index * step
        y = height - 2 - ((value - low) / span) * (height - 4)
        coords.append("{:.1f},{:.1f}".format(x, y))
    return (
        '<svg class="fin-chart" viewBox="0 0 {w} {h}" width="120" height="32" aria-hidden="true">'
        '<polyline fill="none" stroke="var(--c2)" stroke-width="1.5" points="{pts}"/>'
        "</svg>"
    ).format(w=width, h=height, pts=" ".join(coords))


def gauge_svg(pct):
    try:
        value = max(0.0, min(100.0, float(pct)))
    except (TypeError, ValueError):
        value = 0.0
    return (
        '<svg class="fin-chart gauge" viewBox="0 0 100 12" width="100%" height="12" aria-hidden="true">'
        '<rect x="0" y="2" width="100" height="8" rx="4" fill="var(--surface-2)"/>'
        '<rect x="0" y="2" width="{w:.1f}" height="8" rx="4" fill="var(--c3)"/>'
        "</svg>"
    ).format(w=value)