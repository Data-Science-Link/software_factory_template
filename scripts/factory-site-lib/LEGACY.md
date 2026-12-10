# Legacy site renderers

`factory_site/legacy/` is the old four-tab renderer, moved out of
`scripts/factory-site.py` without changing function names or the HTML those
functions emit. It is split into modules because one file would be about
3,000 lines and the package limit is 600 lines per module.

The shell in `shell.py` wraps this HTML. `assets/legacy.css` and
`assets/legacy.js` are the old inline styles and script, loaded only while a
page still sets `legacy=True`. Theme, copy buttons, and primary-nav keyboard
behavior moved to `assets/site.js`. The About loop lives in `assets/about.js`.
Financials toggles live in `assets/financials.js`. The dbt lineage highlight
lives in `assets/architecture.js`.

| Module | Replaced by | What it still draws |
| --- | --- | --- |
| `architecture.py`, `loop_stages.py` | #325, deleted | About is `pages/about.py`. Those two modules are gone. |
| `financials.py`, `financials_data.py`, `financials_tables.py`, `backlog.py` | #326, deleted | Financials is `pages/financials.py`. Those modules are gone. |
| `dbt.py` | #327, deleted | Data & Architecture now renders `pages/architecture.py`. `dbt.html` still redirects to `#dbt`. |
| `common.py`, `shell.py`, `build_helpers.py` | whichever issue deletes the last caller | shared escape/markdown helpers, the old tab shell (unused by the new shell), git version helpers |

`depth_links()` now emits absolute template-repo URLs. That is the one
intentional output change inside this tree: relative `.factory/` links 404
on GitHub Pages.

When a later issue replaces a page it deletes that page's modules, the
matching block of `legacy.css` / `legacy.js`, and the old tests for that
page, and sets `legacy=False` on the page tuple.
