"""Primary pages. Later issues replace one render function each.

Tuple: (filename, label, stem, render, legacy).
`legacy` is true while the page still embeds the moved renderer and needs
assets/legacy.css and assets/legacy.js.
"""
from .about import render_about
from .architecture import render_architecture
from .financials import render_financials

PAGES = (
    ("index.html", "About", "about", render_about, False),
    ("financials.html", "Financials", "financials", render_financials, False),
    ("architecture.html", "Data & Architecture", "architecture", render_architecture, False),
)
