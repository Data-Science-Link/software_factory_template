"""Data & Architecture: system diagram, dbt lineage, contract, and decisions."""
from __future__ import annotations

import json
from html import escape
from pathlib import Path

from ..components import callout, card, data_table, empty_state, esc, sample_badge, section, svg_figure
from .takeaways import alternatives_section, architecture_takeaway
from ..identity import template_link
from .architecture_data import (
    BLOCKS,
    DECISIONS,
    PIPELINE,
    SINGULAR_SENTENCES,
    WHY_DBT,
    column_names,
    contract_rows,
    cost_example,
    description_of,
    example_record,
    feeds_of,
    github_slug,
    grain_of,
    layer_of,
    lineage_sets,
    load_manifest,
    load_schema,
    materialization_of,
    model_prices,
    resource_nodes,
    run_results_summary,
    schema_test_summary,
    singular_from_manifest,
    tests_by_model,
)
from .architecture_svg import lineage_svg, pipeline_svg, system_svg

_PLACEHOLDER = (
    "<h2>dbt</h2>\n"
    '<div class="placeholder"><p>This tab is not available yet. It will be '
    "filled in by a later sub-issue.</p></div>"
)


def render_architecture(ctx):
    manifest = load_manifest(ctx.repo_root)
    nodes = resource_nodes(manifest)
    summary = schema_test_summary(manifest) if manifest else None
    model_count = len(nodes)
    test_count = 0
    if summary:
        test_count = summary["unique"] + summary["not_null"] + summary["other"] + summary["singular"]
    parts = [architecture_takeaway(model_count, test_count, ctx.data_mode == "sample")]
    parts.append(_intro(ctx))
    parts.append(alternatives_section())
    parts.append(_architecture_section(ctx))
    parts.append(_pipeline_section(ctx))
    if not nodes:
        parts.append(section("dbt", "dbt lineage", "", _PLACEHOLDER))
    else:
        parts.append(_dbt_section(ctx, manifest, nodes))
    parts.append(_contract_section(ctx, manifest))
    parts.append(_why_section(ctx))
    if nodes:
        parts.append(_catalog(manifest, nodes))
    return "\n".join(parts)


def _link(ctx, path, label=None):
    href = template_link(path, ctx.repo_root, identity=ctx.identity)
    return '<a href="{}">{}</a>'.format(esc(href), esc(label or path))


def _intro(ctx):
    name = (ctx.identity or {}).get("name") or "this repository"
    jumps = (
        '<nav class="jump" aria-label="On this page">'
        '<a href="#architecture">Architecture</a>'
        '<a href="#pipeline">Data pipeline</a>'
        '<a href="#dbt">dbt</a>'
        '<a href="#contract">Contract</a>'
        '<a href="#why">Why</a>'
        "</nav>"
    )
    return (
        '<header class="page-intro"><p class="lede">How {name}\'s factory turns an issue '
        "into a pull request, and every dollar into a row of data.</p>{jumps}</header>"
    ).format(name=esc(name), jumps=jumps)


def _architecture_section(ctx):
    panel = ['<div class="arch-layout">', '<div class="arch-canvas">']
    panel.append(svg_figure(
        "System architecture",
        "Humans, GitHub, compute, and data. Select a block for what it is, why it is here, and where it lives.",
        system_svg(True) + system_svg(False),
    ))
    panel.append("</div>")
    panel.append('<div class="arch-panel" id="arch-panel" aria-live="polite">')
    for block in BLOCKS:
        panel.append(
            '<article class="arch-entry" id="arch-{id}" data-arch-entry="{id}">'
            "<h3>{title}</h3><dl>"
            "<dt>What it is</dt><dd>{what}</dd>"
            "<dt>Why it's here</dt><dd>{why}</dd>"
            "<dt>Where it lives</dt><dd>{where}</dd>"
            "</dl></article>".format(
                id=esc(block["id"]),
                title=esc(block["title"]),
                what=esc(block["what"]),
                why=esc(block["why"]),
                where=_link(ctx, block["where"]),
            )
        )
    panel.append("</div></div>")
    panel.append(
        '<p class="note">With JavaScript off, every block is listed beside the diagram. '
        "Arrow keys move between blocks when JavaScript is on.</p>"
    )
    return section(
        "architecture",
        "System architecture",
        "So what? Four lanes show who decides, where the work lives, what runs the models, and how a dollar becomes a row.",
        "\n".join(panel),
    )


def _pipeline_section(ctx):
    steps = "".join(
        "<li><strong>{}</strong> {}</li>".format(esc(step["title"]), esc(step["sub"]))
        for step in PIPELINE
    )
    body = [svg_figure(
        "Data pipeline",
        "Run record comment, collect, seed, dbt, mart JSON, static site, Pages.",
        pipeline_svg(True),
        "Collect validates each record, dedupes on run_id, then dbt builds the marts.",
    ), '<ol class="pipe-stack">' + steps + "</ol>"]
    body.append("<h3>Cost cross-check</h3>")
    body.append(
        "<p>Computed cost is uncached input tokens times the input price, plus cached tokens "
        "times the cached price, plus output tokens times the output price, divided by one million. "
        "That number is compared with the provider key's spend delta and stored as "
        "<code>cost_method</code>, <code>key_spend_delta_usd</code>, and <code>cost_check</code> "
        "on each run.</p>"
    )
    prices = model_prices(ctx.models_data)
    if prices:
        rows = []
        for row in prices:
            rows.append((
                row["id"], row["role"],
                _money(row["in"]), _money(row["cached"]), _money(row["out"]),
            ))
        version = (ctx.models_data or {}).get("price_table_version") or ""
        body.append(data_table(
            "Price table {} (USD per million tokens)".format(version),
            ("Model", "Role", "Input", "Cached", "Output"),
            rows,
            numeric_cols=(2, 3, 4),
        ))
    example = cost_example(ctx.data_dir, ctx.models_data)
    body.append(_cost_html(ctx, example))
    return section(
        "pipeline",
        "Data pipeline",
        "One path from an issue comment to a number on Financials, with the cost cross-check underneath.",
        "\n".join(body),
    )


def _money(value):
    from ..currency import format_usd_unit

    if value is None:
        return ""
    text = format_usd_unit(value)
    return "" if text == "\u2014" else text


def _cost_html(ctx, example):
    if not example:
        return empty_state(
            "No worked example in this build",
            "fct_agent_runs has no row to recompute. A live build fills this from the first fact row.",
        )
    badge = sample_badge() if ctx.data_mode == "sample" else ""
    if example.get("missing_price"):
        return (
            "<h3>Worked example</h3>{badge}"
            "<p>Run {run} is in the fact table, and the price table has no row for its model. "
            "The page does not invent a price.</p>"
        ).format(badge=badge, run=esc(example.get("run_id") or "unknown"))
    stored = example.get("stored")
    stored_text = _money(stored) if stored is not None else "not on this row"
    match = ""
    if stored is not None and abs(stored - example["cost"]) <= 0.000001:
        match = " The stored actual cost matches the recomputation."
    elif stored is not None:
        match = " The stored actual cost is {}.".format(_money(stored))
    return (
        "<h3>Worked example</h3>{badge}"
        "<p>First fact row <code>{run}</code>, model <code>{model}</code>"
        "{version}. {formula}.{match}</p>"
        "<p class=\"note\">Stored actual cost: {stored}.</p>"
    ).format(
        badge=badge,
        run=esc(example["run_id"]),
        model=esc(example["model"]),
        version=esc(" (price table " + example["price_version"] + ")") if example.get("price_version") else "",
        formula=esc(example["formula"]),
        match=esc(match),
        stored=esc(stored_text),
    )


def _dbt_section(ctx, manifest, nodes):
    counts, test_names = tests_by_model(manifest)
    upstream, downstream, by_id = lineage_sets(nodes)
    summary = schema_test_summary(manifest)
    seeds = sum(1 for node in nodes if layer_of(node) == "seed")
    models = len(nodes) - seeds
    tests = summary["unique"] + summary["not_null"] + summary["other"] + summary["singular"]
    badge = sample_badge() if ctx.data_mode == "sample" else ""
    results = run_results_summary(ctx.repo_root)
    if results:
        result_text = "{} passed, {} failed, {} warned".format(
            results["pass"], results["fail"], results["warn"]
        )
    else:
        result_text = "not run in this build"
    body = [
        '<p class="badges">{badge}'
        '<span class="dbt-meta-badge">{models} models</span>'
        '<span class="dbt-meta-badge">{seeds} seeds</span>'
        '<span class="dbt-meta-badge">{tests} tests</span>'
        '<span class="dbt-meta-badge">tests {result}</span></p>'.format(
            badge=badge, models=models, seeds=seeds, tests=tests, result=esc(result_text),
        ),
        _docs_banner(ctx.out_dir),
        _steps(),
        _filter_bar(len(nodes)),
        '<div class="lineage-wide">' + svg_figure(
            "dbt lineage",
            "Seed, staging, marts, and the site section each mart feeds. Selecting a node highlights upstream and downstream.",
            lineage_svg(nodes, upstream, by_id, True),
        ) + "</div>",
        _lineage_fallback(nodes),
        '<div id="lineage-detail" class="lineage-detail">'
        "<p>Select a model. With JavaScript off, the catalog below lists every model.</p>"
        "</div>",
        _graph_script(nodes, upstream, downstream, by_id, test_names),
    ]
    return section(
        "dbt",
        "dbt lineage",
        "Generated from the manifest. The layer name is on the column, not only in the color.",
        "\n".join(body),
    )


def _steps():
    steps = (
        ("Source", "Run records become the agent_runs seed."),
        ("Fact", "fct_agent_runs dedupes the seed, normalizes the model, and adds variance and gate flags."),
        ("Model", "Marts sit at the grain each question needs."),
        ("Test", "On a live build, dbt build runs these tests before render. A failed build does not publish the site."),
    )
    items = []
    for title, text in steps:
        items.append("<li><strong>{}.</strong> {}</li>".format(esc(title), esc(text)))
    return '<ol class="track-steps">' + "".join(items) + "</ol>"


def _filter_bar(count):
    return (
        '<div class="dbt-filter" id="dbt-filter-bar">'
        '<label for="dbt-model-search">Search models</label>'
        '<input type="search" id="dbt-model-search" autocomplete="off" '
        'placeholder="Name, layer, or description">'
        '<div class="layer-filters" role="group" aria-label="Layer">'
        '<button type="button" data-layer="all" aria-pressed="true">All</button>'
        '<button type="button" data-layer="seed">seed</button>'
        '<button type="button" data-layer="staging">staging</button>'
        '<button type="button" data-layer="marts">marts</button>'
        "</div>"
        '<button type="button" id="dbt-lineage-clear">Clear lineage highlight</button>'
        '<p id="dbt-filter-count">Showing {n} of {n} models</p>'
        "</div>"
    ).format(n=count)


def _docs_banner(out_dir):
    if (Path(out_dir) / "dbt-docs.html").is_file():
        return '<p><a href="dbt-docs.html">Full dbt docs</a></p>'
    return '<p class="note">Full dbt docs are not available in this build.</p>'


def _names(ids, by_id):
    found = []
    for uid in ids:
        node = by_id.get(uid)
        if node and node.get("name"):
            found.append(node["name"])
    return sorted(found)


def _lineage_fallback(nodes):
    groups = {"seed": [], "staging": [], "marts": [], "site": []}
    for node in nodes:
        layer = layer_of(node)
        if layer not in groups:
            layer = "marts"
        groups[layer].append(node.get("name") or "")
        feed = feeds_of(node.get("name") or "", layer)
        if feed and feed not in groups["site"]:
            groups["site"].append(feed)
    parts = ['<div class="lineage-stack">']
    for layer in ("seed", "staging", "marts", "site"):
        parts.append("<h3>{}</h3><ul>".format(esc(layer)))
        for name in groups[layer]:
            model = name if layer != "site" else "site:" + name
            href = "#model-" + name if layer != "site" else "#dbt"
            parts.append(
                '<li><a class="lineage-fallback" href="{}" data-model="{}" data-layer="{}">{}</a></li>'.format(
                    esc(href), esc(model), esc(layer), esc(name),
                )
            )
        parts.append("</ul>")
    parts.append("</div>")
    return "".join(parts)


def _graph_script(nodes, upstream, downstream, by_id, test_names):
    graph = {"nodes": {}, "upstream": {}, "downstream": {}}
    for node in nodes:
        name = node.get("name") or ""
        uid = node.get("unique_id") or ""
        ups = _names(upstream.get(uid) or [], by_id)
        downs = _names(downstream.get(uid) or [], by_id)
        feed = feeds_of(name, layer_of(node))
        graph["nodes"][name] = {"layer": layer_of(node), "feeds": feed}
        graph["upstream"][name] = ups
        graph["downstream"][name] = downs
        if feed:
            site = "site:" + feed
            graph["downstream"][name] = downs + [site]
            graph["nodes"].setdefault(site, {"layer": "site", "feeds": feed})
            graph["upstream"].setdefault(site, [])
            graph["upstream"][site].append(name)
            graph["downstream"].setdefault(site, [])
    payload = json.dumps(graph, sort_keys=True, separators=(",", ":"))
    payload = payload.replace("<", "\\u003c")
    return '<script type="application/json" id="dbt-lineage-graph">{}</script>'.format(payload)


def _contract_section(ctx, manifest):
    schema = load_schema(ctx.repo_root)
    body = []
    if ctx.data_mode == "sample":
        body.append(sample_badge())
    if not schema:
        body.append(empty_state(
            "Run-record schema is not in this checkout",
            "The field table is rendered from .factory/schemas/run-record.schema.json.",
        ))
    else:
        if schema.get("additionalProperties") is False:
            body.append(callout(
                "info",
                "Unknown top-level keys are rejected (additionalProperties is false).",
            ))
        rows = []
        for row in contract_rows(schema):
            rows.append((
                row["name"], row["type"], row["required"],
                row["enum"], row["feeds"], row["description"],
            ))
        body.append(data_table(
            "Run-record contract",
            ("Field", "Type", "Required", "Enum", "Feeds", "Description"),
            rows,
        ))
    record = example_record(ctx.repo_root)
    if record:
        text = json.dumps(record, sort_keys=True, separators=(", ", ": "))
        body.append(
            "<details><summary>Example record</summary>"
            '<pre class="example-record"><code>{}</code></pre></details>'.format(
                escape(text, quote=False)
            )
        )
    else:
        body.append(empty_state(
            "No example record in this checkout",
            "The collapsed example is examples/sample-runs/gha-100001-1.json.",
        ))
    body.append("<h3>What we assert about the money</h3>")
    if manifest:
        summary = schema_test_summary(manifest)
        body.append(
            "<p>unique: {u}. not_null: {n}. other schema tests: {o}. "
            "singular business-rule tests: {s}.</p>".format(
                u=summary["unique"], n=summary["not_null"],
                o=summary["other"], s=summary["singular"],
            )
        )
        seen = set()
        items = []
        for name in singular_from_manifest(manifest):
            if name in seen:
                continue
            seen.add(name)
            sentence = SINGULAR_SENTENCES.get(name)
            if not sentence:
                sentence = "No plain-English sentence is mapped for this test yet."
            items.append("<li><code>{}</code> — {}</li>".format(esc(name), esc(sentence)))
        if items:
            body.append("<ul>" + "".join(items) + "</ul>")
    else:
        body.append(empty_state(
            "No manifest in this build",
            "Singular tests are listed from the manifest once dbt metadata is present.",
        ))
    return section(
        "contract",
        "Data contract and tests",
        "The field table is the JSON schema. The sentences are the singular dbt tests.",
        "\n".join(body),
    )


def _why_section(ctx):
    cards = []
    for item in DECISIONS:
        href = template_link(".factory/DECISIONS.md", ctx.repo_root, identity=ctx.identity)
        href = href + "#" + github_slug(item["heading"])
        body = (
            "<p><strong>Why.</strong> {why}</p>"
            "<p><strong>Trade-off.</strong> {trade}</p>"
            '<p><a href="{href}">Decision log</a></p>'
        ).format(why=esc(item["why"]), trade=esc(item["tradeoff"]), href=esc(href))
        cards.append(card(item["title"], body))
    bullets = []
    for title, text, path in WHY_DBT:
        bullets.append("<li><strong>{}.</strong> {} {}</li>".format(
            esc(title), esc(text), _link(ctx, path),
        ))
    trade = (
        "<p><strong>Trade-off.</strong> The toolchain is Python plus pinned dbt and DuckDB, "
        "and dbt 1.11 needs Python 3.13 or older. {}</p>"
    ).format(_link(ctx, "factory/dbt/requirements-dbt.txt"))
    body = '<div class="decision-grid">' + "".join(cards) + "</div>"
    body += '<div class="why-dbt"><h3>Why dbt</h3><ul>{}</ul>{}</div>'.format(
        "".join(bullets), trade,
    )
    return section(
        "why",
        "Why we chose this",
        "So what? Each card is a choice with a trade-off, not a slogan. The decision log is the source.",
        body,
    )


def _catalog(manifest, nodes):
    _counts, test_names = tests_by_model(manifest)
    upstream, downstream, by_id = lineage_sets(nodes)
    parts = ['<details class="catalog"><summary>Model catalog</summary>']
    for node in nodes:
        uid = node.get("unique_id") or ""
        name = node.get("name") or ""
        layer = layer_of(node)
        ups = _names(upstream.get(uid) or [], by_id)
        downs = _names(downstream.get(uid) or [], by_id)
        up_html = ", ".join(
            '<a href="#model-{}">{}</a>'.format(esc(item), esc(item)) for item in ups
        ) or "(none)"
        down_html = ", ".join(
            '<a href="#model-{}">{}</a>'.format(esc(item), esc(item)) for item in downs
        ) or "(none)"
        cols = column_names(node, limit=4)
        tests = test_names.get(uid) or []
        parts.append(
            '<section class="dbt-model" id="model-{name}" data-layer="{layer}">'
            "<h3>{name}</h3><p>{desc}</p>"
            "<p>Layer {layer}. Grain {grain}. Columns {cols}. Tests {tests}.</p>"
            "<p><strong>Upstream:</strong> {up}</p>"
            "<p><strong>Downstream:</strong> {down}</p>"
            "<p>Feeds {feed}</p></section>".format(
                name=esc(name),
                layer=esc(layer),
                desc=esc(description_of(node)),
                grain=esc(grain_of(node)),
                cols=esc(", ".join(cols) if cols else "none"),
                tests=esc(str(len(tests))),
                up=up_html,
                down=down_html,
                feed=esc(feeds_of(name, layer) or "not a page mart"),
            )
        )
    parts.append("</details>")
    return section(
        "catalog",
        "Model catalog",
        "The same models as the graph, collapsed. Search above filters this list when JavaScript is on.",
        "\n".join(parts),
    )
