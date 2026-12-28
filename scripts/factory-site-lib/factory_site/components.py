"""Shared HTML components. Pages use these instead of one-off markup.

Text arguments are escaped. Arguments named body, svg, or rows-as-HTML are
already-built markup from other components.
"""
from __future__ import annotations

import hashlib
import html

_TONES = ("", "ok", "warn", "bad", "info")


def esc(value):
    return html.escape(str(value), quote=True)


def _tone_class(base, tone):
    tone = tone if tone in _TONES else ""
    if not tone:
        return base
    return "{} {}-{}".format(base, base, tone)


def _cid(text):
    return hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:8]


def card(title, body, tone="", href=None):
    cls = _tone_class("card", tone)
    inner = "<h3>{}</h3><div class=\"card-body\">{}</div>".format(esc(title), body)
    if href:
        return '<a class="{}" href="{}">{}</a>'.format(cls, esc(href), inner)
    return '<div class="{}">{}</div>'.format(cls, inner)


def stat(label, value, sub="", tone="", icon="", value_html=False):
    cls = _tone_class("stat", tone)
    icon_html = ""
    if icon:
        icon_html = '<span class="stat-icon" aria-hidden="true">{}</span>'.format(esc(icon))
    sub_html = '<span class="stat-sub">{}</span>'.format(esc(sub)) if sub else ""
    value_part = value if value_html else esc(value)
    return (
        '<div class="{}">{}<span class="stat-label">{}</span>'
        '<span class="stat-value">{}</span>{}</div>'
    ).format(cls, icon_html, esc(label), value_part, sub_html)


def pill(text, tone=""):
    return '<span class="{}">{}</span>'.format(_tone_class("pill", tone), esc(text))


def section(section_id, title, lede, body):
    lede_html = '<p class="lede">{}</p>'.format(esc(lede)) if lede else ""
    return (
        '<section class="section" id="{sid}">'
        '<h2><a href="#{sid}">{title}</a></h2>'
        "{lede}{body}</section>"
    ).format(sid=esc(section_id), title=esc(title), lede=lede_html, body=body)


def data_table(caption, columns, rows, numeric_cols=(), html_cols=()):
    numeric = set(numeric_cols)
    html_cells = set(html_cols)
    parts = ['<div class="table-scroll"><table>']
    parts.append("<caption>{}</caption><thead><tr>".format(esc(caption)))
    for index, column in enumerate(columns):
        cls = ' class="num"' if index in numeric else ""
        parts.append("<th scope=\"col\"{}>{}</th>".format(cls, esc(column)))
    parts.append("</tr></thead><tbody>")
    for row in rows:
        parts.append("<tr>")
        for index, cell in enumerate(row):
            tag = "th" if index == 0 else "td"
            scope = ' scope="row"' if index == 0 else ""
            cls = ' class="num"' if index in numeric else ""
            content = cell if index in html_cells else esc(cell)
            parts.append("<{tag}{scope}{cls}>{cell}</{tag}>".format(
                tag=tag, scope=scope, cls=cls, cell=content,
            ))
        parts.append("</tr>")
    parts.append("</tbody></table></div>")
    return "".join(parts)


def empty_state(title, hint, cta=None):
    action = ""
    if cta:
        href, label = cta
        action = '<a class="btn" href="{}">{}</a>'.format(esc(href), esc(label))
    return (
        '<div class="empty"><p class="empty-title">{}</p>'
        '<p class="empty-hint">{}</p>{}</div>'
    ).format(esc(title), esc(hint), action)


def sample_badge():
    return '<span class="badge">Sample data</span>'


def callout(tone, text):
    return '<div class="{}"><p>{}</p></div>'.format(_tone_class("callout", tone), esc(text))


def svg_figure(title, desc, svg, caption=""):
    title_id = "fig-t-{}".format(_cid(title))
    desc_id = "fig-d-{}".format(_cid(desc + title))
    injection = "<title id=\"{tid}\">{title}</title><desc id=\"{did}\">{desc}</desc>".format(
        tid=title_id, did=desc_id, title=esc(title), desc=esc(desc),
    )
    stripped = svg.lstrip()
    if stripped.lower().startswith("<svg"):
        split_at = svg.find(">")
        svg = svg[: split_at + 1] + injection + svg[split_at + 1 :]
    caption_html = "<figcaption>{}</figcaption>".format(esc(caption)) if caption else ""
    return (
        '<figure class="figure" role="img" aria-labelledby="{tid} {did}">'
        "{svg}{caption}</figure>"
    ).format(tid=title_id, did=desc_id, svg=svg, caption=caption_html)


def copy_snippet(text, label=""):
    block_id = "copy-{}".format(_cid(text))
    label_html = '<p class="copy-label">{}</p>'.format(esc(label)) if label else ""
    return (
        '<div class="copy-snippet">{label}'
        '<pre><code id="{bid}">{text}</code></pre>'
        '<button type="button" class="copy-btn" data-copy-source="{bid}">Copy</button>'
        "</div>"
    ).format(label=label_html, bid=block_id, text=esc(text))


def takeaway(headline, thesis, proofs, kicker="Quick takeaway", heading="h1", badge=""):
    """Above-the-fold scan banner: headline, thesis, and 2-3 proof stats.

    `proofs` is a sequence of (label, value) or (label, value, sub). Text is
    escaped. `heading` is h1 or h2 so a page that already has an h1 can reuse
    the same banner without a second top-level title. `badge` is already-built
    markup, such as the sample-data pill.
    """
    tag = heading if heading in ("h1", "h2") else "h1"
    tiles = []
    for item in proofs or ():
        label = item[0]
        value = item[1]
        sub = item[2] if len(item) > 2 else ""
        tiles.append(stat(label, value, sub))
    proof_html = (
        '<div class="takeaway-proofs">{}</div>'.format("".join(tiles)) if tiles else ""
    )
    badge_html = '<p class="takeaway-badge">{}</p>'.format(badge) if badge else ""
    return (
        '<header class="takeaway" id="takeaway">'
        "{badge}"
        '<p class="takeaway-kicker">{kicker}</p>'
        '<{tag} class="takeaway-title">{headline}</{tag}>'
        '<p class="takeaway-thesis">{thesis}</p>'
        "{proofs}</header>"
    ).format(
        badge=badge_html,
        kicker=esc(kicker),
        tag=tag,
        headline=esc(headline),
        thesis=esc(thesis),
        proofs=proof_html,
    )


def compare_card(title, advantage, alternative, when_other):
    """One honest comparison: this approach, the alternative, and when the other wins."""
    body = (
        "<p><strong>This factory.</strong> {adv}</p>"
        "<p><strong>The alternative.</strong> {alt}</p>"
        "<p class=\"compare-when\"><strong>When the other wins.</strong> {when}</p>"
    ).format(adv=esc(advantage), alt=esc(alternative), when=esc(when_other))
    return card(title, body)


def compare_grid(cards_html):
    return '<div class="compare-grid">{}</div>'.format(cards_html)


def progress_bar(value, maximum, tone=""):
    try:
        current = float(value)
        cap = float(maximum)
    except (TypeError, ValueError):
        current, cap = 0.0, 0.0
    if cap <= 0:
        pct = 0.0
        aria_max = 1
        aria_now = 0
    else:
        pct = max(0.0, min(100.0, current / cap * 100.0))
        aria_max = cap
        aria_now = min(current, cap)
    text = "{:.0f}%".format(pct)
    cls = _tone_class("meter", tone)
    return (
        '<div class="{cls}" role="meter" aria-valuemin="0" aria-valuemax="{amax}" '
        'aria-valuenow="{anow}" aria-label="{text}">'
        '<span class="meter-bar" style="width:{pct:.1f}%"></span>'
        '<span class="meter-value">{text}</span></div>'
    ).format(
        cls=cls,
        amax=esc(aria_max),
        anow=esc(aria_now),
        text=text,
        pct=pct,
    )
