# Factory site

A static dashboard generated from this repository's own records. The header
uses the host repository's name. There are three pages:

- **About** (`index.html`) — a quick-takeaway hero, why this factory, a
  "why this vs. alternatives" comparison, the 10-stage loop, who does each
  job, and a six-step how-to. It says the site is the dashboard for financial
  management and for how the factory is used.
- **Financials** (`financials.html`) — a quick takeaway with live budget
  figures, the alternatives comparison, executive summary, budget vs actual,
  spend by work type and model, cost per issue and PR, prediction accuracy,
  and the forecast of planned work at `#forecast`.
- **Data & Architecture** (`architecture.html`) — a quick takeaway, the
  alternatives comparison, system diagram, the path from a run record to a
  mart, manifest lineage, the run-record contract, and the decision cards.
  `dbt.html` redirects to `#dbt`.

`backlog.html` and `dbt.html` are tiny redirects to those anchors. They are not
tabs. `dbt-docs.html` is dbt's own static docs and is copied only by a live
build.

JavaScript is progressive enhancement. The pages stay readable with it off.
`assets/site.js` only cycles the theme, copies a snippet, and toggles "show
more". `assets/about.js` selects a loop stage on About. Financials toggles
and the work-type CSV live in `assets/financials.js`. Data & Architecture
loads `assets/architecture.js` for the diagram panel and lineage highlight.

## Module map

`scripts/factory-site.py` is a thin entry point. The package is
`scripts/factory-site-lib/factory_site/` so a product-repo install that copies
`scripts/` picks it up.

| Module | Role |
| --- | --- |
| `build.py` | Flags, load inputs, write pages, copy assets, write redirects |
| `identity.py` | Repo name (`--repo`, then env, then git origin, then directory name) and template-repo links |
| `shell.py` | One page shell: skip link, brand, nav, sample banner, footer |
| `components.py` | Shared card, stat, pill, section, table, empty state, badge, callout, figure, copy snippet, meter |
| `charts.py` | SVG charts (moved unchanged from `factory/site/charts.py`) |
| `pages/` | One module per page. `PAGES` is the registry |
| `legacy/` | Today's renderers, mapped in `scripts/factory-site-lib/LEGACY.md` |
| `assets/` | `tokens.css`, `base.css`, `components.css`, `site.js`, page files such as `about.css` / `about.js`, `financials.css` / `financials.js`, and `architecture.css` / `architecture.js`, plus `legacy.css` / `legacy.js` |

## How to add a page

1. Add `pages/<name>.py` with a `render(ctx)` function. `ctx` has `identity`,
   `repo_root`, `data_dir`, `out_dir`, `models`, `build_time`, `data_mode`,
   and `factory_version`.
2. Register `(filename, label, stem, render, legacy)` in `pages/__init__.py`.
   `legacy=True` loads the old stylesheet and script.
3. Use `components.py` and the token names. Do not add a color or a look-alike
   component.
4. Give the page an anchor id when another URL should land on a section.

## Tokens

All color, type, and spacing live in `assets/tokens.css`. Light and dark are
the same names under `:root` and `[data-theme="dark"]`. Later pages use those
names and add no new colors. Chart series are `--c1` through `--c6`, in order.

## Size budgets

Enforced by `scripts/factory-site-smoke.py`:

- each primary page: 80 KB or less
- each redirect: 1 KB or less
- `tokens.css` + `base.css` + `components.css`: 30 KB or less
- `site.js`: 8 KB or less
- no `http(s)` URL in a stylesheet `href`, a `src`, or a CSS `url()` (an
  `<a href>` to GitHub or docs is fine)

## Sample vs live

`bash scripts/factory-site-build.sh --sample` (and `--offline`) passes
`--data-mode sample`. The page shows a banner, "Sample data" in the footer,
and a sample badge. A live build passes `--data-mode live` and says "live
data". Sample builds read committed fixtures and do not call the network.

```bash
bash scripts/factory-site-build.sh --sample
python3 -m http.server -d site
```

Pin the clock when you need a byte-identical second build:

```bash
python3 scripts/factory-site.py --out site --data site-data --repo-root . \
  --data-mode sample --now "2026-11-11 12:00:00"
```

`site/` and `site-data/` are gitignored.
