"""HTML for the cloud-versus-local comparison. Math lives in local_ai_roi."""
from __future__ import annotations

import json

from ..components import esc, pill, sample_badge, section
from .financials_data import money
from .local_ai_roi import (
    DEFAULT_STREAMS,
    DEFAULT_USD_PER_KWH,
    HOURS_PER_YEAR,
    MAX_STREAMS,
    PRESETS,
    cloud_anchor,
    continuous_phrase,
    default_preset,
    evaluate,
    format_count,
    format_hours,
    meter_widths,
    money_or_zero,
)

_LAPTOP = (
    '<svg class="compare-art" viewBox="0 0 200 96" aria-hidden="true">'
    '<rect x="46" y="8" width="108" height="68" rx="8" fill="var(--surface-2)" stroke="var(--text)" stroke-width="2"/>'
    '<rect x="56" y="18" width="88" height="46" rx="3" fill="var(--bg)"/>'
    '<rect x="56" y="52" width="72" height="6" rx="3" fill="var(--warn)"/>'
    '<path d="M28 78h144l-10 10H38z" fill="var(--border)"/>'
    '<path d="M162 24c8-6 8-14 0-20M170 30c10-8 10-18 0-26" fill="none" stroke="var(--warn)" stroke-width="2" stroke-linecap="round"/>'
    "</svg>"
)


def workers_svg(count, svg_id=""):
    count = max(1, min(MAX_STREAMS, int(count)))
    width = 8 + count * 36
    parts = []
    for index in range(count):
        x = 4 + index * 36
        parts.append(
            '<rect x="{x}" y="8" width="30" height="48" rx="6" fill="var(--accent-soft)" stroke="var(--accent)" stroke-width="2"/>'.format(x=x)
        )
        parts.append(
            '<path d="M{a} 36h14" stroke="var(--c3)" stroke-width="2" stroke-linecap="round"/>'.format(a=x + 8)
        )
    ident = ' id="{}"'.format(svg_id) if svg_id else ""
    return (
        '<svg class="workers-art"{ident} viewBox="0 0 {width} 64" aria-hidden="true">{body}</svg>'
    ).format(ident=ident, width=width, body="".join(parts))


def _client_payload(anchor):
    rate = anchor.get("cost_per_hour")
    per_pr = anchor.get("cost_per_pr")
    monthly = anchor.get("monthly_spend_usd") or 0
    payload = {
        "rate": rate,
        "perPr": per_pr,
        "monthly": monthly,
        "zero": bool(anchor.get("zero_spend")),
    }
    return esc(json.dumps(payload, separators=(",", ":")))


def _headline(anchor, result):
    status = result["status"]
    if status == "zero":
        return "No variable spend yet", "Break-even hours appear once runs record a variable cost and a duration."
    if status == "no_duration":
        return (
            "Duration not recorded",
            "Variable spend is {}, but these runs have no duration, so hours are not computed.".format(
                money_or_zero(anchor.get("spend_usd"))
            ),
        )
    if status == "never":
        return (
            "Does not break even",
            "Electricity at these assumptions is {}/h, at least the cloud rate of {}/h. More streams add machines or queue time. They do not create a payback.".format(
                money(result["power_usd_per_hour"]),
                money(result["cloud_usd_per_hour"]),
            ),
        )
    phrase = continuous_phrase(result["break_even_hours"])
    sub = "One rig. Hardware plus electricity equals this repo's cloud spend for the same hours."
    if phrase:
        sub += " About {}.".format(phrase)
    return format_hours(result["break_even_hours"]), sub


def _track_svg(result):
    hours = result.get("break_even_hours")
    showing = result.get("status") == "hours" and hours and hours > 0
    hours_text = format_hours(hours) if showing else "not a positive number"
    title = "Break-even timeline"
    desc = (
        "The bar is the local runtime required to recover one rig ({}). "
        "A tick marks one year of continuous runtime when payback is longer than a year."
    ).format(hours_text)
    pay = 624 if showing else 0
    if showing and hours > HOURS_PER_YEAR:
        tick_x = 8 + 624 * (HOURS_PER_YEAR / hours)
        tick_w = 6
        note = "The tick is one year of continuous runtime. The end of the bar is break-even."
    elif showing:
        tick_x = 8
        tick_w = 0
        note = "Break-even falls inside the first year of continuous runtime."
    else:
        tick_x = 8
        tick_w = 0
        note = "No payback mark, because break-even hours are not a positive number."
    mark = "1" if showing else "0"
    track = (
        '<rect x="8" y="14" width="624" height="14" rx="7" fill="var(--surface-2)"/>'
        '<rect id="roi-pay-bar" x="8" y="14" width="{pay}" height="14" rx="7" fill="var(--accent)"/>'
        '<rect id="roi-year-tick" x="{tick_x:.1f}" y="6" width="{tick_w}" height="30" fill="var(--text)"/>'
        '<circle id="roi-mark" cx="626" cy="21" r="7" fill="var(--on-accent)" stroke="var(--accent)" stroke-width="3" opacity="{mark}"/>'
    ).format(pay=pay, tick_x=tick_x, tick_w=tick_w, mark=mark)
    svg = (
        '<svg class="roi-track" viewBox="0 0 640 44" role="img" aria-labelledby="roi-track-title roi-track-desc">'
        '<title id="roi-track-title">{title}</title>'
        '<desc id="roi-track-desc">{desc}</desc>'
        "{track}</svg>"
    ).format(title=esc(title), desc=esc(desc), track=track)
    return svg, note


def render_about_cloud(anchor, sample):
    """Graphic comparison plus a compact ROI card. Hours use the default preset."""
    preset = default_preset()
    result = evaluate(
        anchor, preset["hardware_usd"], preset["watts"], DEFAULT_USD_PER_KWH, 1
    )
    headline, sub = _headline(anchor, result)
    badge = sample_badge() if sample else ""
    rate = result.get("cloud_usd_per_hour")
    if result["status"] == "hours" and rate:
        detail = " {} assumption ({} · {:.0f} W · ${:.2f}/kWh) against this repo's cloud rate of {}/h.".format(
            preset["label"],
            money(preset["hardware_usd"]),
            preset["watts"],
            DEFAULT_USD_PER_KWH,
            money(rate),
        )
    else:
        detail = " The full comparison uses a {} assumption ({} · {:.0f} W).".format(
            preset["label"], money(preset["hardware_usd"]), preset["watts"]
        )
    teaser = (
        '<a class="card card-info roi-teaser" href="financials.html#local-ai-roi">'
        "{badge}<h3>Cloud vs. local AI</h3>"
        '<p class="roi-hours">{hours}</p>'
        "<p>{sub}{detail}</p>"
        "<p>See the breakdown</p>"
        "</a>"
    ).format(hours=esc(headline), badge=badge, sub=esc(sub), detail=esc(detail))
    graphic = (
        '<div class="compare">'
        '<article class="compare-col">'
        "<h3>One local machine</h3>"
        "{laptop}"
        '<p class="compare-stat">1 stream</p>'
        "<p>RAM, VRAM, and heat set the limit. The next job waits.</p>"
        "<p>Files, browser sessions, SSH keys, and shell config sit on that same computer.</p>"
        "</article>"
        '<p class="visually-hidden">Compared with</p>'
        '<article class="compare-col compare-cloud">'
        "<h3>Many cloud workers</h3>"
        "{workers}"
        '<p class="compare-stat">Parallel isolated branches</p>'
        "<p>Each job runs in an ephemeral GitHub Actions runner or cloud VM, scoped to the repo. Isolates runs from your workstation and reduces local-machine exposure.</p>"
        "<p>Inference keys stay in repo-scoped Actions secrets, with a spend limit on each key. Cloud agents run with no secrets.</p>"
        "</article>"
        "</div>"
    ).format(laptop=_LAPTOP, workers=workers_svg(DEFAULT_STREAMS))
    return '<div id="cloud-vs-local">{graphic}{teaser}</div>'.format(graphic=graphic, teaser=teaser)


def _slider(id_, label, min_, max_, step, value, output, out_id):
    return (
        "<label>{label}"
        '<input id="{id}" type="range" min="{min}" max="{max}" step="{step}" value="{value}">'
        '<output id="{out}" for="{id}">{output}</output>'
        "</label>"
    ).format(
        label=esc(label),
        id=esc(id_),
        min=esc(min_),
        max=esc(max_),
        step=esc(step),
        value=esc(value),
        out=esc(out_id),
        output=esc(output),
    )


def _cell(text, cell_id=""):
    ident = ' id="{}"'.format(cell_id) if cell_id else ""
    return "<td{ident}>{text}</td>".format(ident=ident, text=esc(text))


def render_financials_roi(runs, prs, monthly, rate, sample):
    anchor = cloud_anchor(runs, prs, monthly, rate)
    preset = default_preset()
    result = evaluate(
        anchor,
        preset["hardware_usd"],
        preset["watts"],
        DEFAULT_USD_PER_KWH,
        DEFAULT_STREAMS,
    )
    headline, sub = _headline(anchor, result)
    track, scale_note = _track_svg(result)
    cloud_w, power_w = meter_widths(result.get("cloud_usd_per_hour"), result["power_usd_per_hour"])
    buttons = []
    for item in PRESETS:
        pressed = item["id"] == preset["id"]
        buttons.append(
            '<button type="button" data-roi-preset="{pid}" data-hw="{hw:.0f}" data-w="{watts:.0f}" aria-pressed="{pressed}">{label} · {price} · {watts:.0f} W</button>'.format(
                pid=esc(item["id"]),
                hw=item["hardware_usd"],
                watts=item["watts"],
                pressed="true" if pressed else "false",
                label=esc(item["label"]),
                price=money(item["hardware_usd"]),
            )
        )
    if result["status"] == "hours":
        hours_cell = format_hours(result["break_even_hours"])
        pr_cell = format_count(result["equivalent_prs"], "PR", "PRs")
        month_cell = format_count(result["equivalent_months"], "month", "months")
    elif result["status"] == "never":
        hours_cell = "Does not break even"
        pr_cell = "—"
        month_cell = "—"
    elif result["status"] == "no_duration":
        hours_cell = "—"
        pr_cell = format_count(result["hardware_only_prs"], "PR", "PRs")
        month_cell = format_count(result["equivalent_months"], "month", "months")
    else:
        hours_cell = "—"
        pr_cell = "—"
        month_cell = "—"
    if result["status"] == "no_duration":
        pr_note = "PRs and months here are hardware divided by measured unit cost. Electricity is excluded because duration is missing."
    elif result["status"] == "hours":
        pr_note = "Equivalent PRs and months are the cloud dollars over that payback, divided by measured cost per PR and monthly variable spend. Not a forecast."
    else:
        pr_note = ""
    per_pr = anchor.get("cost_per_pr")
    cloud_parallel = "{} workers · $0 extra hardware · {}".format(
        result["streams"],
        money(per_pr) + " per PR" if per_pr else "per-PR rate not recorded",
    )
    local_parallel = "{}x hardware ({}) or one rig and a {}x queue".format(
        result["streams"], money(result["parallel_capital_usd"]), result["streams"]
    )
    rate_text = money(result["cloud_usd_per_hour"]) + "/h" if result.get("cloud_usd_per_hour") else "—"
    power_text = "{}/h at {:.0f} W".format(money(result["power_usd_per_hour"]), result["watts"])
    parallel_cell = "{} or a {}x queue".format(money(result["parallel_capital_usd"]), result["streams"])
    fixed = anchor.get("fixed_monthly_usd")
    fixed_sentence = ""
    if fixed:
        fixed_sentence = " Recorded fixed costs are {} per month and are not part of the hourly rate. A local rig does not replace that subscription.".format(
            money(fixed)
        )
    runtime = "not recorded"
    if anchor.get("duration_hours"):
        hours = anchor["duration_hours"]
        if hours >= 1:
            runtime = "{:,.2f} hours".format(hours)
        else:
            runtime = "{:,.2f} hours ({:,.0f} min)".format(hours, hours * 60.0)
    anchor_bits = (
        "<li>Variable spend {} across {} runs</li>"
        "<li>Recorded runtime {}</li>"
        "<li>Cloud rate {}</li>"
        "<li>Cost per PR {} ({} PRs)</li>"
        "<li>Monthly variable spend {}</li>"
        "<li>Month-to-date variable {}</li>"
    ).format(
        money_or_zero(anchor.get("spend_usd")),
        anchor.get("run_count") or 0,
        esc(runtime),
        esc(rate_text),
        money_or_zero(per_pr) if per_pr else "—",
        anchor.get("pr_count") or 0,
        money_or_zero(anchor.get("monthly_spend_usd")),
        money_or_zero(anchor.get("mtd_variable_usd")),
    )
    badge = sample_badge() if sample else ""
    meter = (
        '<div class="roi-bar-row"><span>Cloud rate</span>'
        '<svg class="roi-meter" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">'
        '<rect x="0" y="0" width="100" height="10" fill="var(--surface-2)"/>'
        '<rect id="roi-cloud-bar" x="0" y="0" width="{cloud:.2f}" height="10" fill="var(--c2)"/>'
        "</svg><span id=\"roi-cloud-val\">{rate}</span></div>"
        '<div class="roi-bar-row"><span>Local electricity</span>'
        '<svg class="roi-meter" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">'
        '<rect x="0" y="0" width="100" height="10" fill="var(--surface-2)"/>'
        '<rect id="roi-power-bar" x="0" y="0" width="{power:.2f}" height="10" fill="var(--warn)"/>'
        "</svg><span id=\"roi-power-val\">{ptxt}</span></div>"
    ).format(cloud=cloud_w, power=power_w, rate=esc(rate_text), ptxt=esc(money(result["power_usd_per_hour"]) + "/h"))
    rows = (
        "<tr><th scope=\"row\">Upfront hardware</th><td>$0 (rented runners)</td>{hw}</tr>"
        "<tr><th scope=\"row\">Electricity</th><td>Included in the metered rate</td>{power}</tr>"
        "<tr><th scope=\"row\">Cost per runtime hour</th><td>{rate}</td><td>Power, plus hardware until payback</td></tr>"
        "<tr><th scope=\"row\">Cost per PR</th><td>{per}</td><td>Not a measured local rate</td></tr>"
        "<tr><th scope=\"row\">Parallel streams</th><td id=\"roi-cloud-parallel\">{cloud_p}</td>{parallel}</tr>"
        "<tr><th scope=\"row\">Break-even hours, one rig</th><td>—</td>{hours}</tr>"
        "<tr><th scope=\"row\">Equivalent PRs</th><td>—</td>{prs}</tr>"
        "<tr><th scope=\"row\">Months at recorded variable spend</th><td>—</td>{months}</tr>"
    ).format(
        hw=_cell(money(result["hardware_usd"]), "roi-cell-hardware"),
        power=_cell(power_text, "roi-cell-power"),
        rate=esc(rate_text),
        per=esc(money_or_zero(per_pr) if per_pr else "—"),
        cloud_p=esc(cloud_parallel),
        parallel=_cell(parallel_cell, "roi-cell-parallel"),
        hours=_cell(hours_cell, "roi-cell-hours"),
        prs=_cell(pr_cell, "roi-cell-prs"),
        months=_cell(month_cell, "roi-cell-months"),
    )
    controls = "".join((
        _slider(
            "roi-hardware",
            "Hardware price, USD (assumption)",
            "0",
            "20000",
            "100",
            "{:.0f}".format(preset["hardware_usd"]),
            money(preset["hardware_usd"]),
            "roi-hardware-out",
        ),
        _slider(
            "roi-watts",
            "Power draw, watts (assumption)",
            "0",
            "1500",
            "10",
            "{:.0f}".format(preset["watts"]),
            "{:.0f} W".format(preset["watts"]),
            "roi-watts-out",
        ),
        _slider(
            "roi-kwh",
            "Electricity, $ per kWh (assumption)",
            "0",
            "0.80",
            "0.01",
            "{:.2f}".format(DEFAULT_USD_PER_KWH),
            "${:.2f}/kWh".format(DEFAULT_USD_PER_KWH),
            "roi-kwh-out",
        ),
        _slider(
            "roi-streams",
            "Parallel streams to match (assumption)",
            "1",
            str(MAX_STREAMS),
            "1",
            str(DEFAULT_STREAMS),
            str(DEFAULT_STREAMS),
            "roi-streams-out",
        ),
    ))
    body = (
        '<div class="roi-flags">{badge}{pill}</div>'
        '<div id="roi-root" data-roi="{payload}">'
        '<ul class="roi-anchor">{anchor}</ul>'
        '<div class="fin-switch" role="group" aria-label="Hardware presets">{buttons}</div>'
        '<div class="roi-controls">{controls}</div>'
        '<p class="roi-static-note">Figures match the Workstation preset, $0.16/kWh, and 4 parallel streams. Scripting updates them from the controls.</p>'
        '<div class="roi-layout">'
        "<div>"
        '<p class="roi-kicker">Break-even on one rig</p>'
        '<p class="roi-headline" id="roi-headline">{headline}</p>'
        '<p id="roi-sub">{sub}</p>'
        "{track}"
        '<p class="roi-scale-note" id="roi-scale-note">{scale}</p>'
        "{meters}"
        "</div>"
        '<div class="roi-parallel">'
        "<h3>Parallel gap</h3>"
        '<p id="roi-cloud-side">{cloud_side}</p>'
        "{workers}"
        '<p id="roi-local-parallel">{local_p}</p>'
        "{laptop}"
        "<p>Cloud workers keep the same cost per PR and add no machine. Matching those streams locally multiplies hardware, or one rig queues the work.</p>"
        "</div>"
        "</div>"
        '<div class="table-scroll"><table>'
        "<caption>Cloud factory (measured) versus one local rig (assumptions)</caption>"
        "<thead><tr><th scope=\"col\">Item</th><th scope=\"col\">Cloud factory</th><th scope=\"col\">Local rig</th></tr></thead>"
        "<tbody>{rows}</tbody></table></div>"
        '<p id="roi-prs-note" class="source-note">{pr_note}</p>'
        '<p class="source-note">One-rig hours = hardware / (cloud $ per hour - watts / 1000 * $ per kWh). '
        "Parallel streams multiply local hardware, or the queue, and do not change that per-rig payback. "
        "Cloud $ per hour is variable model spend / recorded run duration."
        " Sources: fct_agent_runs, agg_spend_by_pr, agg_spend_monthly, rpt_run_rate.{fixed}</p>"
        "</div>"
    ).format(
        badge=badge,
        pill=pill("Assumptions, not telemetry"),
        payload=_client_payload(anchor),
        anchor=anchor_bits,
        buttons="".join(buttons),
        controls=controls,
        headline=esc(headline),
        sub=esc(sub),
        track=track,
        scale=esc(scale_note),
        meters=meter,
        cloud_side=esc(cloud_parallel),
        workers=workers_svg(result["streams"], "roi-workers"),
        local_p=esc(local_parallel),
        laptop=_LAPTOP,
        rows=rows,
        pr_note=esc(pr_note),
        fixed=esc(fixed_sentence),
    )
    return section(
        "local-ai-roi",
        "Cloud factory vs. local AI",
        "Hours of local AI runtime to match this repo's cloud spend. Hardware, watts, electricity, and streams are assumptions you can edit. Cloud dollars come from the marts.",
        body,
    )
