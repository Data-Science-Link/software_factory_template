"""Loop SVG, detail panel, and no-JS list. All three read the same stages."""
from __future__ import annotations

import json

from ..components import esc, section

def _actor_token(actors, actor_id):
    for key, _label, token in actors:
        if key == actor_id:
            return token
    return "c6"

def _stage_fields(stage):
    return (
        ("Who acts", stage["who"]),
        ("Produces", stage["produces"]),
        ("Guardrail", stage["guardrail"]),
        ("Typical cost", stage["cost"]),
    )


def _detail_html(stage):
    rows = []
    for label, value in _stage_fields(stage):
        rows.append("<dt>{}</dt><dd>{}</dd>".format(esc(label), esc(value)))
    return "<h3>{}</h3><p>{}</p><dl>{}</dl>".format(
        esc(stage["label"]), esc(stage["summary"]), "".join(rows),
    )


def _json_blob(stages):
    payload = []
    for index, stage in enumerate(stages, start=1):
        payload.append({
            "id": stage["id"],
            "label": stage["label"],
            "n": index,
            "summary": stage["summary"],
            "who": stage["who"],
            "produces": stage["produces"],
            "guardrail": stage["guardrail"],
            "cost": stage["cost"],
        })
    blob = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
    return blob.replace("<", "\\u003c").replace("&", "\\u0026").replace(">", "\\u003e")


def _loop_svg(stages, actors):
    width, height = 132, 44
    columns = (96, 264, 432, 600, 768)
    top, bottom = 16, 112
    positions = [(columns[i], top) for i in range(5)]
    positions += [(columns[4 - i], bottom) for i in range(5)]
    parts = [
        '<svg class="loop-svg" viewBox="0 0 960 188" role="group" aria-labelledby="loop-title loop-desc">',
        "<title id=\"loop-title\">Ten-stage factory loop</title>",
        "<desc id=\"loop-desc\">Idea through Feedback, then back to Idea. Select a stage for the detail.</desc>",
        '<rect x="8" y="4" width="944" height="180" rx="16" fill="var(--surface-2)"></rect>',
        '<defs><marker id="loop-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">',
        '<path d="M0 0 L10 5 L0 10 z" fill="var(--muted)"></path></marker></defs>',
    ]
    mid_top = top + height / 2
    mid_bot = bottom + height / 2
    for index in range(4):
        x1 = columns[index] + width + 2
        x2 = columns[index + 1] - 10
        parts.append(
            '<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#loop-arrow)"></line>'.format(
                x1=x1, x2=x2, y=mid_top,
            )
        )
    parts.append(
        '<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#loop-arrow)"></line>'.format(
            x=columns[4] + width / 2, y1=top + height + 2, y2=bottom - 10,
        )
    )
    for index in range(4):
        right = columns[4 - index]
        left = columns[3 - index]
        parts.append(
            '<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="var(--muted)" stroke-width="1.6" marker-end="url(#loop-arrow)"></line>'.format(
                x1=right - 2, x2=left + width + 10, y=mid_bot,
            )
        )
    tip_x = columns[0] - 2
    parts.append(
        '<g id="loop-return"><path d="M{x} {y1} H22 V{y2} H{tip}" fill="none" stroke="var(--accent)" stroke-width="2.2"></path>'.format(
            x=columns[0] - 8, y1=mid_bot, y2=mid_top, tip=tip_x - 8,
        )
    )
    parts.append(
        '<polygon points="{x},{y} {a},{b} {a},{c}" fill="var(--accent)"></polygon>'.format(
            x=tip_x, y=mid_top, a=tip_x - 12, b=mid_top - 6, c=mid_top + 6,
        )
    )
    parts.append(
        '<text x="28" y="96" fill="var(--accent)" font-size="12" font-family="var(--font-sans)">loop</text></g>'
    )
    for index, stage in enumerate(stages):
        x, y = positions[index]
        color = "--{}".format(_actor_token(actors, stage['actor']))
        label = "Stage {}: {}".format(index + 1, stage["label"])
        pressed = "true" if index == 0 else "false"
        parts.append(
            '<g class="loop-node{selected}" data-stage="{sid}" data-loop-control="wide" role="button" tabindex="0" aria-pressed="{pressed}" aria-label="{label}">'.format(
                selected=" is-selected" if index == 0 else "",
                sid=esc(stage["id"]),
                pressed=pressed,
                label=esc(label),
            )
        )
        parts.append(
            '<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="var(--surface)" stroke="var({color})" stroke-width="2"></rect>'.format(
                x=x, y=y, w=width, h=height, color=color,
            )
        )
        parts.append(
            '<text x="{x}" y="{y}" text-anchor="middle" fill="var(--text)" font-size="14" font-family="var(--font-sans)">{label}</text></g>'.format(
                x=x + width / 2, y=y + 28, label=esc(stage["label"]),
            )
        )
    parts.append("</svg>")
    return "".join(parts)


def _compact_steps(stages, actors):
    items = []
    for index, stage in enumerate(stages):
        color = "--{}".format(_actor_token(actors, stage['actor']))
        pressed = "true" if index == 0 else "false"
        items.append(
            '<li><button type="button" class="loop-step{selected}" data-stage="{sid}" data-loop-control="compact" aria-pressed="{pressed}" style="border-left-color:var({color})"><span class="loop-step-n">{n}</span><span><strong>{label}</strong><span class="loop-step-who">{who}</span></span></button></li>'.format(
                selected=" is-selected" if index == 0 else "",
                sid=esc(stage["id"]),
                pressed=pressed,
                color=color,
                n=index + 1,
                label=esc(stage["label"]),
                who=esc(stage["who"]),
            )
        )
    return '<ol class="loop-compact">{}</ol>'.format("".join(items))


def _static_list(stages):
    items = []
    for stage in stages:
        rows = []
        for label, value in _stage_fields(stage):
            rows.append("<dt>{}</dt><dd>{}</dd>".format(esc(label), esc(value)))
        items.append(
            "<li id=\"stage-{sid}\"><h3>{label}</h3><p>{summary}</p><dl>{rows}</dl></li>".format(
                sid=esc(stage["id"]),
                label=esc(stage["label"]),
                summary=esc(stage["summary"]),
                rows="".join(rows),
            )
        )
    return '<h3 class="list-title">Every stage, in order</h3><ol class="loop-list">{}</ol>'.format(
        "".join(items)
    )


def _legend(actors):
    items = []
    for _key, label, token in actors:
        items.append(
            '<li><span class="swatch" style="background:var(--{token})"></span>{label}</li>'.format(
                token=token, label=esc(label),
            )
        )
    return '<ul class="legend">{}</ul>'.format("".join(items))


def render_how(stages, actors):
    panel = '<div id="loop-stage-detail" class="detail" aria-live="polite">{}</div>'.format(
        _detail_html(stages[0])
    )
    blob = '<script type="application/json" id="loop-stages-data">{}</script>'.format(_json_blob(stages))
    body = (
        '<div id="how-loop">'
        '<div class="loop-wide">{svg}</div>'
        '{compact}{legend}{panel}{static}{blob}</div>'
    ).format(
        svg=_loop_svg(stages, actors),
        compact=_compact_steps(stages, actors),
        legend=_legend(actors),
        panel=panel,
        static=_static_list(stages),
        blob=blob,
    )
    return section(
        "how",
        "How it works",
        "Ten stages, then back to Idea. Select a stage. Arrow keys move.",
        body,
    )
