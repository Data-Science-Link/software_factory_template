"""Old Architecture page (now shown on About). Replaced by #325."""

import re
from pathlib import Path

import yaml

from .common import (
    _json_script_payload,
    _load_budget,
    esc,
    format_currency,
    numbered_steps,
    parse_markdown_table,
    render_copyable_codeblock,
    render_inline_markdown,
    render_table,
    repo_agnostic_copy,
    section_from_markdown,
)
from .loop_stages import FACTORY_LOOP_STAGES


SECTION_NOT_FOUND = "section not found in FACTORY.md"


def render_loop_cards(steps):
    out = ['<div class="loop-cards">']
    for num, text in steps:
        body = repo_agnostic_copy(text).strip()
        title = str(num)
        desc = ""
        m = re.match(r"^\d+\.\s*(.*?)\s*(?:—|-)\s*(.*)$", body, re.DOTALL)
        if m:
            title = m.group(1).strip()
            desc = m.group(2).strip()
        else:
            m2 = re.match(r"^\d+\.\s*(.*)$", body, re.DOTALL)
            if m2:
                title = m2.group(1).strip()
        out.append('<div class="loop-card">')
        out.append(
            '<h3 class="loop-card-title">{}</h3>'.format(render_inline_markdown(title))
        )
        if desc:
            out.append(
                '<p class="loop-card-desc">{}</p>'.format(render_inline_markdown(desc))
            )
        out.append("</div>")
    out.append("</div>")
    return "\n".join(out)


def loop_svg():
    """Inline SVG loop diagram for the nine factory stages. Deterministic, offline."""
    stages = [
        "idea",
        "triage",
        "spec",
        "review",
        "build",
        "verify",
        "merge",
        "monitor",
        "feedback",
    ]
    node_w = 96
    node_h = 38
    per_row = 5
    gap = 26
    arrow = 12
    x0 = 6
    y1 = 8
    y2 = 68
    parts = ['<svg class="loop-diagram" viewBox="0 0 {} {}" '
             'role="img" '
             'aria-label="Factory loop diagram">'.format(
                 x0 * 2 + per_row * node_w + (per_row - 1) * (gap + arrow),
                 y2 + node_h + 8,
             )]
    positions = []
    for i, stage in enumerate(stages):
        row = i // per_row
        col = i % per_row
        x = x0 + col * (node_w + gap + arrow)
        y = y1 if row == 0 else y2
        positions.append((x, y))
        parts.append(
            '<rect x="{}" y="{}" width="{}" height="{}" rx="6" '
            'fill="#eef0f4" stroke="#1f2430" stroke-width="1.5"/>'.format(
                x, y, node_w, node_h
            )
        )
        parts.append(
            '<text x="{}" y="{}" text-anchor="middle" font-size="12" '
            'fill="#1f2430">{}</text>'.format(
                x + node_w / 2, y + node_h / 2 + 4, esc(stage)
            )
        )
    for i in range(len(stages) - 1):
        if i % per_row == per_row - 1:
            continue
        x1, y1p = positions[i]
        x2, _y2p = positions[i + 1]
        ax = x1 + node_w + 3
        ay = y1p + node_h / 2
        bx = x2 - 3
        parts.append(
            '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1f2430" '
            'stroke-width="2" marker-end="url(#arrow)"/>'.format(ax, ay, bx - arrow, ay)
        )
    last = positions[per_row - 1]
    first_next = positions[per_row]
    parts.append(
        '<line x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1f2430" '
        'stroke-width="2" marker-end="url(#arrow)"/>'.format(
            last[0] + node_w / 2, last[1] + node_h,
            first_next[0] + node_w / 2, first_next[1],
        )
    )
    defs = (
        '<defs><marker id="arrow" markerWidth="10" markerHeight="10" '
        'refX="9" refY="3" orient="auto" markerUnits="strokeWidth">'
        '<path d="M0,0 L0,6 L9,3 z" fill="#1f2430"/></marker></defs>'
    )
    return "\n".join([defs] + parts + ["</svg>"])


def newcomer_pitch():
    return (
        '<div class="pitch">'
        "<p>Work enters as a GitHub issue, gets triaged into a written spec, and a "
        "low-cost <code>/oc</code> bot build turns it into a pull request for a human "
        "to review and ship. Every run tracks its own cost so you always know what "
        "each change costs.</p>"
        "</div>"
    )


def human_decides_box():
    return (
        '<div class="human-decides">'
        "<h3>What a human decides</h3>"
        "<ul>"
        "<li>Spec approval before hard (standard or complex) work runs.</li>"
        "<li>Merge approval for normal- and high-risk changes.</li>"
        "<li>The budget each run is allowed to spend.</li>"
        "</ul>"
        "</div>"
    )


def depth_links(repo_root="."):
    """Method docs live in the template repo. Relative hrefs 404 on GitHub Pages."""
    from ..identity import template_link

    items = (
        (".factory/FACTORY.md", "the full factory playbook."),
        ("ADOPTING.md", "how to adopt and use this factory."),
        ("docs/SETUP.md", "set up a new repo."),
    )
    lines = ['<div class="depth-links">', "<h3>For depth</h3>", "<ul>"]
    for path, blurb in items:
        lines.append(
            '<li><a href="{}">{}</a> — {}</li>'.format(
                esc(template_link(path, repo_root)), esc(path), blurb
            )
        )
    lines.extend(["</ul>", "</div>"])
    return "\n".join(lines)


QUICKSTART_COMMANDS = (
    "bash scripts/install-hooks.sh",
    "python3 scripts/factory-doctor.py",
    "bash scripts/factory-site-build.sh --sample",
)


def architecture_quickstart():
    blocks = []
    for idx, cmd in enumerate(QUICKSTART_COMMANDS):
        blocks.append(render_copyable_codeblock(cmd, "quickstart-cmd-{}".format(idx)))
    return (
        "<h2>Quickstart</h2>"
        '<p class="quickstart-intro">Run these from the repository root after cloning. '
        "They install hooks, verify guardrails, and build the offline sample site.</p>"
        + "".join(blocks)
    )


def _format_when_value(value):
    if isinstance(value, list):
        bits = []
        for item in value:
            if isinstance(item, dict):
                bits.append(
                    ", ".join(
                        "{}={}".format(k, item[k]) for k in sorted(item.keys())
                    )
                )
            else:
                bits.append(str(item))
        return "[{}]".format(" | ".join(bits))
    if isinstance(value, dict):
        return "{{{}}}".format(
            ", ".join("{}={}".format(k, v) for k, v in sorted(value.items()))
        )
    return str(value)


def when_text(when):
    if not when:
        return "(always)"
    if isinstance(when, dict):
        return ", ".join(
            "{}={}".format(k, _format_when_value(v))
            for k, v in sorted(when.items())
        )
    return str(when)


def load_mode(repo_root):
    path = Path(repo_root) / ".factory" / "mode.yml"
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        return None
    mode = data.get("mode")
    return str(mode) if mode is not None else None


def render_active_factory_config(repo_root, models_data):
    """Live summary from mode.yml, models.yaml, and factory/budget.yml when present."""
    parts = [
        "<h2>Active Factory Configuration</h2>",
        '<div id="active-factory-config" class="config-summary card">',
        "<h3>Live configuration</h3>",
        '<dl class="config-dl">',
    ]

    mode_path = Path(repo_root) / ".factory" / "mode.yml"
    if mode_path.is_file():
        mode = load_mode(repo_root)
        parts.append(
            "<dt>Factory mode</dt><dd>{}</dd>".format(
                esc(mode if mode else "(unset in mode.yml)")
            )
        )
    else:
        parts.append(
            '<dt>Factory mode</dt><dd class="note-inline">'
            ".factory/mode.yml not found</dd>"
        )

    models_path = Path(repo_root) / ".factory" / "models.yaml"
    models = models_data.get("models") if models_data else None
    if models_path.is_file() and models:
        tier_lines = []
        for entry in models:
            model_id = entry.get("id", "")
            if not model_id:
                continue
            status = entry.get("status") or "unspecified"
            price_in = entry.get("price_in_per_mtok")
            price_out = entry.get("price_out_per_mtok")
            price_bit = ""
            if price_in is not None and price_out is not None:
                price_bit = " · ${}/{} in/out per Mtok".format(price_in, price_out)
            tier_lines.append("{} ({}){}".format(model_id, status, price_bit))
        if tier_lines:
            parts.append(
                "<dt>Model tiers</dt><dd><ul class=\"config-tier-list\">"
            )
            for line in tier_lines:
                parts.append("<li>{}</li>".format(esc(line)))
            parts.append("</ul></dd>")
        else:
            parts.append(
                '<dt>Model tiers</dt><dd class="note-inline">'
                "models key empty in models.yaml</dd>"
            )
        rules = models_data.get("routing_rules") or []
        if rules:
            parts.append(
                "<dt>Routing rules</dt><dd>{} active rules "
                "(first match wins)</dd>".format(len(rules))
            )
    else:
        parts.append(
            '<dt>Model tiers</dt><dd class="note-inline">'
            ".factory/models.yaml not found or has no models list</dd>"
        )

    budget_path = Path(repo_root) / "factory" / "budget.yml"
    budget = _load_budget(repo_root)
    if budget_path.is_file() and budget:
        weekly = budget.get("weekly_usd")
        monthly = budget.get("monthly_usd")
        weekly_s = (
            format_currency(float(weekly))
            if weekly is not None
            else "not set"
        )
        monthly_s = (
            format_currency(float(monthly))
            if monthly is not None
            else "not set"
        )
        parts.append(
            "<dt>Budget caps</dt><dd>Weekly {} · Monthly {}</dd>".format(
                esc(weekly_s), esc(monthly_s)
            )
        )
    else:
        parts.append(
            '<dt>Budget caps</dt><dd class="note-inline">'
            "factory/budget.yml not found</dd>"
        )

    parts.append("</dl></div>")
    return "\n".join(parts)


def render_interactive_factory_loop():
    """Nine-stage loop strip with inspectable detail panel and inline SVG."""
    parts = [
        '<div id="factory-loop-interactive" class="factory-loop-interactive">',
        '<div class="loop-stage-bar" role="tablist" aria-label="Factory loop stages">',
    ]
    for stage in FACTORY_LOOP_STAGES:
        parts.append(
            '<button type="button" class="loop-stage-btn" role="tab" '
            'id="loop-stage-{}" data-stage="{}" aria-selected="false" '
            'aria-controls="loop-stage-detail" tabindex="-1">{}</button>'.format(
                esc(stage["id"]),
                esc(stage["id"]),
                esc(stage["label"]),
            )
        )
    parts.append("</div>")
    parts.append(
        '<div id="loop-stage-detail" class="loop-stage-detail" role="tabpanel" '
        'aria-live="polite" tabindex="0">'
        '<p class="loop-stage-placeholder">Select a stage to inspect its '
        "description, inputs, outputs, and guardrails.</p></div>"
    )
    parts.append(
        '<script type="application/json" id="loop-stages-data">'
        + _json_script_payload(list(FACTORY_LOOP_STAGES))
        + "</script>"
    )
    parts.append(loop_svg())
    parts.append("</div>")
    return "\n".join(parts)


def architecture_html(repo_root, models_data, factory_md):
    parts = []

    # Live config summary from repo YAML when present.
    parts.append(render_active_factory_config(repo_root, models_data))

    # Newcomer pitch.
    parts.append(newcomer_pitch())

    # Interactive nine-stage loop with inline SVG.
    parts.append("<h2>The loop</h2>")
    parts.append(render_interactive_factory_loop())

    # Loop step cards.
    parts.append("<h2>Loop steps</h2>")
    loop = section_from_markdown(factory_md, "Loop")
    if loop is None:
        parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Loop)")))
    else:
        steps = numbered_steps(loop)
        if steps:
            parts.append(render_loop_cards(steps))
        else:
            parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Loop)")))

    # What a human decides.
    parts.append(human_decides_box())

    # Depth links.
    parts.append(depth_links(repo_root))

    # Offline quickstart commands with copy controls.
    parts.append(architecture_quickstart())

    # Roles table.
    parts.append("<h2>Roles</h2>")
    roles = section_from_markdown(factory_md, "Roles")
    if roles is None:
        parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Roles)")))
    else:
        rendered = render_table(parse_markdown_table(roles), agnostic=True)
        if rendered:
            parts.append(rendered)
        else:
            parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Roles)")))

    # Merge authority table.
    parts.append("<h2>Merge authority</h2>")
    merge = section_from_markdown(factory_md, "Merge authority (by design)")
    if merge is None:
        merge = section_from_markdown(factory_md, "Merge authority")
    if merge is None:
        parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Merge authority)")))
    else:
        rendered = render_table(parse_markdown_table(merge), agnostic=True)
        if rendered:
            parts.append(rendered)
        else:
            parts.append('<p class="note">{}</p>'.format(esc(SECTION_NOT_FOUND + " (Merge authority)")))

    # Models and prices table.
    parts.append("<h2>Models and prices</h2>")
    models = models_data.get("models")
    if not models:
        parts.append("<p>models not found in models.yaml</p>")
    else:
        header = ["Model", "Provider", "$ in / Mtok", "$ cached / Mtok", "$ out / Mtok", "Context", "Status"]
        rows = [header]
        for m in models:
            rows.append(
                [
                    m.get("id", ""),
                    m.get("provider", ""),
                    m.get("price_in_per_mtok", ""),
                    m.get("price_cached_per_mtok", ""),
                    m.get("price_out_per_mtok", ""),
                    m.get("context", ""),
                    m.get("status", ""),
                ]
            )
        parts.append(render_table(rows, agnostic=True))

    # Routing rules in first-match order with their model.
    parts.append("<h2>Routing rules (first match wins)</h2>")
    rules = models_data.get("routing_rules")
    if not rules:
        parts.append("<p>routing_rules not found in models.yaml</p>")
    else:
        header = ["Rule", "Description", "When", "Model"]
        rows = [header]
        for r in rules:
            rows.append(
                [
                    r.get("rule", ""),
                    r.get("description", ""),
                    when_text(r.get("when")),
                    r.get("model", ""),
                ]
            )
        parts.append(render_table(rows, agnostic=True))

    # Guard checks.
    parts.append("<h2>Guard checks</h2>")
    checks = models_data.get("checks")
    if not checks:
        parts.append("<p>checks not found in models.yaml</p>")
    else:
        header = ["Rule", "Description", "When", "Action"]
        rows = [header]
        for c in checks:
            rows.append(
                [
                    c.get("rule", ""),
                    c.get("description", ""),
                    when_text(c.get("when")),
                    c.get("action", ""),
                ]
            )
        parts.append(render_table(rows, agnostic=True))

    return "\n".join(parts)
