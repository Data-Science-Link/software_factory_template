"""Old four-tab page shell (inline CSS/JS injection, ARIA tab bar)."""

import html

from .common import esc, legacy_asset


TAB_LABELS = (
    ("index.html", "Architecture"),
    ("financials.html", "Financials"),
    ("backlog.html", "Backlog"),
    ("dbt.html", "dbt"),
)


def _page_stem(filename):
    if filename == "index.html":
        return "architecture"
    return filename.replace(".html", "")


def build_tabs(active):
    parts = []
    for filename, label in TAB_LABELS:
        stem = _page_stem(filename)
        tab_id = "tab-{}".format(stem)
        panel_id = "panel-{}".format(stem)
        is_active = filename == active
        cls = ' class="active"' if is_active else ""
        selected = "true" if is_active else "false"
        tabindex = "0" if is_active else "-1"
        parts.append(
            '<a href="{}" id="{}" role="tab" aria-selected="{}" '
            'aria-controls="{}" tabindex="{}"{}>{}</a>'.format(
                esc(filename),
                esc(tab_id),
                selected,
                esc(panel_id),
                tabindex,
                cls,
                esc(label),
            )
        )
    return "\n      ".join(parts)


def site_enhancement_css():
    return (
        '<style id="factory-site-enhancements">\n'
        + legacy_asset("legacy.css")
        + "</style>"
    )


def theme_toggle_markup():
    return (
        '<button type="button" id="theme-toggle" aria-pressed="false" '
        'title="Toggle light and dark theme">Theme</button>'
    )


def site_enhancement_script():
    return "<script>\n" + legacy_asset("legacy.js") + "</script>"


def enhance_page_html(html, active_filename="index.html"):
    """Inject shared offline UX (theme, filters, export, copy) into rendered HTML."""
    stem = _page_stem(active_filename)
    panel_id = "panel-{}".format(stem)
    tab_id = "tab-{}".format(stem)
    if "</head>" in html:
        html = html.replace("</head>", site_enhancement_css() + "\n</head>", 1)
    html = html.replace(
        '<nav class="tabs" aria-label="Site tabs">',
        '<nav class="tabs" role="tablist" aria-label="Site tabs">',
        1,
    )
    html = html.replace(
        "<main class=\"content\">",
        '<main class="content" id="{}" role="tabpanel" aria-labelledby="{}" '
        'tabindex="0">'.format(panel_id, tab_id),
        1,
    )
    marker = '<header class="site-header">\n  <h1>'
    if marker in html:
        html = html.replace(
            marker,
            '<header class="site-header">\n  <div class="site-header-row">\n  <h1>',
            1,
        )
        html = html.replace(
            "</h1>\n  <nav class=\"tabs\"",
            "</h1>\n  " + theme_toggle_markup() + '\n  </div>\n  <nav class="tabs"',
            1,
        )
    html = html.replace("</body>", site_enhancement_script() + "\n</body>", 1)
    return html
