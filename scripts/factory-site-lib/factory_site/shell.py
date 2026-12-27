"""Page shell: skip link, brand header, primary nav, sample banner, footer."""
from __future__ import annotations

from pathlib import Path
from string import Template

from .components import esc

_PAGE = Template(
    """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
$base_tag
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>$title</title>
<meta name="description" content="$description">
<script>
(function () {
  try {
    var theme = localStorage.getItem("factory-site-theme");
    if (theme === "light" || theme === "dark") {
      document.documentElement.setAttribute("data-theme", theme);
    }
  } catch (e) {}
})();
</script>
<link rel="stylesheet" href="assets/tokens.css">
<link rel="stylesheet" href="assets/base.css">
<link rel="stylesheet" href="assets/components.css">
$extra_css
</head>
<body>
<a class="skip-link" href="#main">Skip to content</a>
<header class="site-header">
  <div class="wrap header-bar">
    <div class="brand">
      $mark
      <span class="brand-name">$name</span>
      $owner
    </div>
    <p class="header-tag">Software factory dashboard</p>
    <nav class="tabs" aria-label="Primary">
      $tabs
    </nav>
    <button type="button" class="theme-toggle" id="theme-toggle" aria-pressed="false" aria-label="Theme: auto">Theme: auto</button>
  </div>
</header>
$banner
<main id="main">
  <div class="wrap">
$content
  </div>
</main>
<footer class="site-footer">
  <div class="wrap">
    <p>Factory $version · built $build_time UTC · $data_mode$repo_link · <a href="$docs_url">Method docs</a></p>
  </div>
</footer>
<script src="assets/site.js" defer></script>
$extra_js
</body>
</html>
"""
)

def base_href_tag(base_path: str | None) -> str:
    """Optional <base> so the site works when mounted under a subpath on Pages."""
    raw = (base_path or "").strip()
    if not raw or raw == "/":
        return ""
    if not raw.endswith("/"):
        raw += "/"
    return '<base href="{}">'.format(esc(raw))


_MARK = (
    '<svg class="brand-mark" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">'
    '<path fill="currentColor" d="M12 2.2 20.5 7v10L12 21.8 3.5 17V7L12 2.2z"/>'
    "</svg>"
)


def render_tabs(pages, current_filename):
    parts = []
    for filename, label, _stem, _render, _legacy in pages:
        current = ' aria-current="page"' if filename == current_filename else ""
        parts.append(
            '<a href="{}"{}>{}</a>'.format(esc(filename), current, esc(label))
        )
    return "\n      ".join(parts)


def _page_assets(stem, legacy):
    """Legacy sheets stay on pages that still embed the old renderer.

    A page also loads assets/<stem>.css and assets/<stem>.js when those files
    exist, so one page can ship its own sheet without editing the others.
    Page sheets come after the legacy sheet so they can override it.
    """
    assets = Path(__file__).resolve().parent / "assets"
    css = []
    js = []
    if legacy:
        css.append('<link rel="stylesheet" href="assets/legacy.css">')
        js.append('<script src="assets/legacy.js" defer></script>')
    if (assets / "{}.css".format(stem)).is_file():
        css.append('<link rel="stylesheet" href="assets/{}.css">'.format(esc(stem)))
    if (assets / "{}.js".format(stem)).is_file():
        js.append('<script src="assets/{}.js" defer></script>'.format(esc(stem)))
    return "\n".join(css), "\n".join(js)


def render_page(identity, page, content_html, meta, tabs_html):
    """Render one primary page. `page` is a PAGES tuple."""
    filename, label, stem, _render, legacy = page
    name = identity.get("name") or "this repository"
    title = "{} · {} · factory dashboard".format(label, name)
    description = (
        "{} software factory dashboard for financial management "
        "and for seeing how the factory works."
    ).format(name)
    owner_html = ""
    if identity.get("owner"):
        owner_html = '<span class="brand-owner">{}</span>'.format(
            esc(identity["owner"] + "/")
        )
    banner = ""
    if meta.get("data_mode") == "sample":
        banner = (
            '<p class="sample-banner" role="status">'
            "SAMPLE DATA - built from fixtures, not this repo's runs</p>"
        )
    repo_link = ""
    if identity.get("url"):
        repo_link = ' · <a href="{}">Repository</a>'.format(esc(identity["url"]))
    extra_css, extra_js = _page_assets(stem, legacy)
    mode_label = "sample data" if meta.get("data_mode") == "sample" else "live data"
    return _PAGE.substitute(
        title=esc(title),
        description=esc(description),
        base_tag=base_href_tag(meta.get("base_path")),
        extra_css=extra_css,
        mark=_MARK,
        name=esc(name),
        owner=owner_html,
        tabs=tabs_html,
        banner=banner,
        content=content_html,
        version=esc(meta.get("factory_version") or "unknown"),
        build_time=esc(meta.get("build_time") or ""),
        data_mode=esc(mode_label),
        repo_link=repo_link,
        docs_url=esc(meta.get("docs_url") or ""),
        extra_js=extra_js,
    )
