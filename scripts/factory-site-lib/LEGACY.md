# Legacy site renderers

`factory_site/legacy/` is the old four-tab renderer, moved out of
`scripts/factory-site.py` without changing function names or the HTML those
functions emit. It is split into modules because one file would be about
3,000 lines and the package limit is 600 lines per module.

The shell in `shell.py` wraps this HTML. `assets/legacy.css` and
`assets/legacy.js` are the old inline styles and script, loaded only while a
page still sets `legacy=True`. Theme, copy buttons, and primary-nav keyboard
behavior moved to `assets/site.js`; `legacy.js` keeps backlog filters, CSV
export, and the dbt lineage highlight. The About loop lives in `assets/about.js`.
Loop-only rules that share a selector with Financials or dbt stay in
`legacy.css` until those pages drop the legacy stylesheet.

| Module | Replaced by | What it still draws |
| --- | --- | --- |
| `architecture.py`, `loop_stages.py` | #325, deleted | About is `pages/about.py`. Those two modules are gone. |
| `financials.py`, `financials_data.py`, `financials_tables.py` | #326 | Financials cards, charts, marts |
| `backlog.py` | #326 | Backlog sections, anchored at `#forecast` on Financials |
| `dbt.py` | #327, deleted | Data & Architecture now renders `pages/architecture.py`. `dbt.html` still redirects to `#dbt`. |
| `common.py`, `shell.py`, `build_helpers.py` | whichever issue deletes the last caller | shared escape/markdown helpers, the old tab shell (unused by the new shell), git version helpers |

`depth_links()` now emits absolute template-repo URLs. That is the one
intentional output change inside this tree: relative `.factory/` links 404
on GitHub Pages.

When a later issue replaces a page it deletes that page's modules, the
matching block of `legacy.css` / `legacy.js`, and the old tests for that
page, and sets `legacy=False` on the page tuple.
