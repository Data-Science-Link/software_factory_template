"""Old dbt page (now Data & Architecture #dbt). Replaced by #327."""

import importlib.util
import json
from pathlib import Path

from .common import SCRIPTS_DIR, TEMPLATE_ROOT, _load_json, esc, placeholder_html


DBT_LAYERS = ("seed", "staging", "marts")
DBT_LAYER_DEPTH = {"seed": 0, "staging": 1, "marts": 2, "other": 3}


def _dbt_export_module():
    path = SCRIPTS_DIR / "factory-site-dbt-export.py"
    spec = importlib.util.spec_from_file_location("factory_site_dbt_export", path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _dbt_offline_manifest_roots(repo_root):
    repo = Path(repo_root)
    template_root = TEMPLATE_ROOT
    if (repo / "factory" / "dbt" / "models").is_dir():
        return [repo]
    if _dbt_manifest_path(repo_root).is_file():
        return [template_root]
    if (repo / "factory" / "dbt" / "target").is_dir():
        return [template_root]
    return [repo]


def _dbt_manifest_for_site(repo_root):
    export = _dbt_export_module()
    offline = None
    if export is not None:
        for root in _dbt_offline_manifest_roots(repo_root):
            candidate = export.build_offline_manifest(root)
            model_count = sum(
                1
                for n in (candidate.get("nodes") or {}).values()
                if isinstance(n, dict) and n.get("resource_type") == "model"
            )
            if model_count:
                offline = candidate
                break
    manifest_path = _dbt_manifest_path(repo_root)
    on_disk = _load_json(manifest_path) if manifest_path.is_file() else None
    if offline is None:
        return on_disk
    if on_disk is None:
        return offline
    return export.merge_manifests(on_disk, offline)


def _dbt_manifest_path(repo_root):
    return Path(repo_root) / "factory" / "dbt" / "target" / "manifest.json"


def _dbt_catalog_path(repo_root):
    return Path(repo_root) / "factory" / "dbt" / "target" / "catalog.json"


def _dbt_layer(node):
    if node.get("resource_type") == "seed":
        return "seed"
    path = (node.get("original_file_path") or node.get("path") or "").lower()
    fqn = node.get("fqn") or []
    if "staging" in path or (len(fqn) > 1 and fqn[1] == "staging"):
        return "staging"
    if "marts" in path or (len(fqn) > 1 and fqn[1] == "marts"):
        return "marts"
    return "other"


def _dbt_resource_nodes(manifest):
    nodes = manifest.get("nodes") or {}
    out = []
    for node in nodes.values():
        if not isinstance(node, dict):
            continue
        rt = node.get("resource_type")
        if rt in ("model", "seed"):
            out.append(node)
    out.sort(key=lambda n: (DBT_LAYER_DEPTH.get(_dbt_layer(n), 9), n.get("name") or ""))
    return out


def _dbt_unique_by_name(nodes):
    by_name = {}
    for node in nodes:
        name = node.get("name")
        if name:
            by_name[name] = node
    return by_name


def _dbt_description(node):
    text = (node.get("description") or "").strip()
    return text if text else "no description"


def _dbt_materialization(node):
    cfg = node.get("config") or {}
    mat = cfg.get("materialized")
    if mat:
        return str(mat)
    if node.get("resource_type") == "seed":
        return "seed"
    return "view"


def _dbt_column_count(node):
    cols = node.get("columns")
    if isinstance(cols, dict):
        return len(cols)
    return 0


def _dbt_tests_by_model(manifest):
    by_model = {}
    names_by_model = {}
    for node in (manifest.get("nodes") or {}).values():
        if not isinstance(node, dict) or node.get("resource_type") != "test":
            continue
        deps = (node.get("depends_on") or {}).get("nodes") or []
        label = node.get("name") or "test"
        meta = node.get("test_metadata") or {}
        if meta.get("name"):
            label = "{}.{}".format(meta.get("name"), meta.get("column_name") or "")
        for dep in deps:
            by_model[dep] = by_model.get(dep, 0) + 1
            names_by_model.setdefault(dep, []).append(label)
    for dep in names_by_model:
        names_by_model[dep].sort()
    return by_model, names_by_model


def _dbt_lineage_sets(nodes):
    by_id = {n.get("unique_id"): n for n in nodes if n.get("unique_id")}
    ids = set(by_id)
    upstream = {}
    downstream = {}
    for uid, node in by_id.items():
        parents = [
            p for p in (node.get("depends_on") or {}).get("nodes") or []
            if p in ids
        ]
        upstream[uid] = parents
        for p in parents:
            downstream.setdefault(p, []).append(uid)
    for uid in downstream:
        downstream[uid].sort()
    return upstream, downstream, by_id


def _dbt_model_link(name, by_name):
    if name in by_name:
        return '<a href="#model-{}">{}</a>'.format(esc(name), esc(name))
    return esc(name)


def _dbt_docs_banner(out_dir):
    docs = Path(out_dir) / "dbt-docs.html"
    if docs.is_file():
        return (
            '<p><a href="dbt-docs.html">Full interactive lineage</a> '
            "(dbt static docs)</p>"
        )
    return (
        '<p class="note">Full interactive dbt docs are not available in this build '
        "(run a live <code>dbt docs generate --static</code> build to produce "
        "<code>dbt-docs.html</code>).</p>"
    )


def _dbt_badge(value, label):
    return '<span class="dbt-meta-badge" title="{}">{}</span>'.format(
        esc(label), esc(str(value))
    )


def _dbt_model_search_blob(node):
    bits = [
        node.get("name") or "",
        _dbt_layer(node),
        _dbt_materialization(node),
        _dbt_description(node),
    ]
    return " ".join(bits)


def _dbt_filter_toolbar(model_count):
    return "\n".join(
        [
            '<div class="dbt-filter" id="dbt-filter-bar">',
            '<label class="backlog-search-label" for="dbt-model-search">'
            "Filter models</label>",
            '<input type="search" id="dbt-model-search" class="dbt-search" '
            'autocomplete="off" placeholder="Name, layer, or description" />',
            '<div class="dbt-filter-toolbar">',
            '<button type="button" class="btn-secondary" id="dbt-lineage-clear">'
            "Clear lineage highlight</button>",
            "</div>",
            '<p class="dbt-filter-count" id="dbt-filter-count">Showing '
            "{} of {} models</p>".format(model_count, model_count),
            "</div>",
        ]
    )


def _dbt_lineage_graph_json(nodes, upstream, downstream, by_id):
    graph = {"nodes": {}, "upstream": {}, "downstream": {}}
    for node in nodes:
        name = node.get("name") or ""
        if not name:
            continue
        uid = node.get("unique_id") or ""
        graph["nodes"][name] = {"unique_id": uid, "layer": _dbt_layer(node)}
        up = []
        for parent_id in upstream.get(uid) or []:
            parent = by_id.get(parent_id)
            if parent and parent.get("name"):
                up.append(parent["name"])
        down = []
        for child_id in downstream.get(uid) or []:
            child = by_id.get(child_id)
            if child and child.get("name"):
                down.append(child["name"])
        graph["upstream"][name] = sorted(up)
        graph["downstream"][name] = sorted(down)
    payload = json.dumps(graph, sort_keys=True, separators=(",", ":"))
    payload = payload.replace("</", "<\\/")
    return (
        '<script type="application/json" id="dbt-lineage-graph">'
        + payload
        + "</script>"
    )


def _dbt_model_table(nodes, by_name, test_counts):
    if not nodes:
        return '<p class="note">No models found in manifest.</p>'
    parts = [
        '<table id="dbt-models-table"><thead><tr>',
        "<th>Name</th><th>Layer</th><th>Materialization</th>",
        "<th>Description</th><th>Columns</th><th>Tests</th>",
        "</tr></thead><tbody>",
    ]
    for node in nodes:
        uid = node.get("unique_id") or ""
        name = node.get("name") or ""
        col_count = _dbt_column_count(node)
        test_count = test_counts.get(uid, 0)
        parts.append(
            '<tr class="dbt-model-row" data-search="{}">'.format(
                esc(_dbt_model_search_blob(node))
            )
        )
        parts.append(
            '<td><a href="#model-{}">{}</a></td>'.format(esc(name), esc(name))
        )
        parts.append("<td>{}</td>".format(esc(_dbt_layer(node))))
        parts.append("<td>{}</td>".format(esc(_dbt_materialization(node))))
        parts.append("<td>{}</td>".format(esc(_dbt_description(node))))
        parts.append(
            "<td>{}</td>".format(
                _dbt_badge(col_count, "Column count") if col_count else "—"
            )
        )
        parts.append(
            "<td>{}</td>".format(
                _dbt_badge(test_count, "Attached tests") if test_count else "—"
            )
        )
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "\n".join(parts)


def _dbt_model_details(nodes, by_name, upstream, downstream, test_names):
    by_uid = {n.get("unique_id"): n for n in nodes if n.get("unique_id")}
    parts = ["<h2>Model details</h2>"]
    for node in nodes:
        uid = node.get("unique_id") or ""
        name = node.get("name") or ""
        parts.append(
            '<section class="dbt-model" id="model-{}" data-search="{}">'.format(
                esc(name), esc(_dbt_model_search_blob(node))
            )
        )
        parts.append("<h3>{}</h3>".format(esc(name)))
        parts.append("<p>{}</p>".format(esc(_dbt_description(node))))
        up_links = []
        for parent_id in upstream.get(uid) or []:
            parent = by_uid.get(parent_id)
            if parent and parent.get("name"):
                up_links.append(_dbt_model_link(parent["name"], by_name))
        down_links = []
        for child_id in downstream.get(uid) or []:
            child = by_uid.get(child_id)
            if child and child.get("name"):
                down_links.append(_dbt_model_link(child["name"], by_name))
        parts.append(
            "<p><strong>Upstream:</strong> {}</p>".format(
                ", ".join(up_links) if up_links else "(none)"
            )
        )
        parts.append(
            "<p><strong>Downstream:</strong> {}</p>".format(
                ", ".join(down_links) if down_links else "(none)"
            )
        )
        tests = test_names.get(uid) or []
        if tests:
            parts.append("<p><strong>Data tests:</strong></p><ul>")
            for t in tests:
                parts.append("<li>{}</li>".format(esc(t)))
            parts.append("</ul>")
        else:
            parts.append("<p><strong>Data tests:</strong> (none listed)</p>")
        cols = node.get("columns") or {}
        if isinstance(cols, dict) and cols:
            parts.append(
                "<table><thead><tr><th>Column</th><th>Description</th></tr>"
                "</thead><tbody>"
            )
            for col_name in sorted(cols):
                col = cols[col_name] or {}
                desc = (col.get("description") or "").strip() or "no description"
                parts.append(
                    "<tr><th>{}</th><td>{}</td></tr>".format(
                        esc(col_name), esc(desc)
                    )
                )
            parts.append("</tbody></table>")
        else:
            parts.append('<p class="note">No column metadata in manifest.</p>')
        parts.append("</section>")
    return "\n".join(parts)


def _dbt_lineage_svg(nodes, upstream, by_name):
    layers = {layer: [] for layer in DBT_LAYERS}
    for node in nodes:
        layer = _dbt_layer(node)
        if layer in layers:
            layers[layer].append(node)
        elif layer == "other":
            layers["marts"].append(node)
    for layer in layers:
        layers[layer].sort(key=lambda n: n.get("name") or "")
    col_w = 130
    node_h = 30
    gap_y = 10
    gap_x = 50
    margin = 12
    max_rows = max((len(layers[l]) for l in DBT_LAYERS), default=1)
    height = margin * 2 + max_rows * (node_h + gap_y)
    width = margin * 2 + len(DBT_LAYERS) * col_w + (len(DBT_LAYERS) - 1) * gap_x
    positions = {}
    by_uid = {n.get("unique_id"): n for n in nodes if n.get("unique_id")}
    parts = [
        '<svg class="dbt-lineage" viewBox="0 0 {} {}" role="img" '
        'aria-label="dbt model lineage by layer">'.format(width, height)
    ]
    parts.append(
        '<defs><marker id="dbt-arrow" markerWidth="8" markerHeight="8" '
        'refX="7" refY="3" orient="auto" markerUnits="strokeWidth">'
        '<path d="M0,0 L0,6 L7,3 z" fill="#1f2430"/></marker></defs>'
    )
    for col, layer in enumerate(DBT_LAYERS):
        x = margin + col * (col_w + gap_x)
        parts.append(
            '<text x="{}" y="{}" text-anchor="middle" font-size="11" '
            'font-weight="600" fill="#555d6b">{}</text>'.format(
                x + col_w / 2, margin, esc(layer)
            )
        )
        for row, node in enumerate(layers[layer]):
            y = margin + 16 + row * (node_h + gap_y)
            uid = node.get("unique_id")
            name = node.get("name") or ""
            positions[uid] = (x + col_w / 2, y + node_h / 2, x, y)
            parts.append(
                '<g class="dbt-lineage-node" data-model="{}" tabindex="0" '
                'role="button" aria-label="Highlight lineage for {}">'.format(
                    esc(name), esc(name)
                )
            )
            parts.append(
                '<rect x="{}" y="{}" width="{}" height="{}" rx="5" '
                'fill="#eef0f4" stroke="#1f2430" stroke-width="1.2"/>'.format(
                    x, y, col_w, node_h
                )
            )
            label = name if len(name) <= 16 else name[:14] + "…"
            parts.append(
                '<text x="{}" y="{}" text-anchor="middle" font-size="10" '
                'fill="#1f2430">{}</text>'.format(
                    x + col_w / 2, y + node_h / 2 + 3, esc(label)
                )
            )
            parts.append("</g>")
    for node in nodes:
        uid = node.get("unique_id")
        if uid not in positions:
            continue
        to_name = node.get("name") or ""
        cx, cy, _, _ = positions[uid]
        for parent_id in upstream.get(uid) or []:
            if parent_id not in positions:
                continue
            px, py, _, _ = positions[parent_id]
            _, _, px0, _ = positions[parent_id]
            _, _, nx0, _ = positions[uid]
            x1 = px0 + col_w
            y1 = py
            x2 = nx0
            y2 = cy
            par_node = by_uid.get(parent_id)
            from_name = (par_node.get("name") or "") if par_node else ""
            parts.append(
                '<line class="dbt-lineage-edge" data-from="{}" data-to="{}" '
                'x1="{}" y1="{}" x2="{}" y2="{}" stroke="#1f2430" '
                'stroke-width="1.5" marker-end="url(#dbt-arrow)"/>'.format(
                    esc(from_name), esc(to_name), x1, y1, x2, y2
                )
            )
    parts.append("</svg>")
    return "\n".join(parts)


def dbt_html(repo_root, out_dir):
    manifest = _dbt_manifest_for_site(repo_root)
    if manifest is None:
        return placeholder_html("dbt")

    catalog_path = _dbt_catalog_path(repo_root)
    catalog_note = ""
    if catalog_path.is_file():
        catalog = _load_json(catalog_path)
        if catalog is None:
            catalog_note = '<p class="note">catalog.json was present but could not be parsed.</p>'
    else:
        catalog_note = (
            '<p class="note">No catalog.json (row counts omitted; manifest-only view).</p>'
        )

    nodes = _dbt_resource_nodes(manifest)
    if not nodes:
        return (
            "<h2>dbt</h2>\n"
            + _dbt_docs_banner(out_dir)
            + '<p class="note">Manifest loaded but contains no models or seeds.</p>'
        )

    by_name = _dbt_unique_by_name(nodes)
    test_counts, test_names = _dbt_tests_by_model(manifest)
    upstream, downstream, by_id = _dbt_lineage_sets(nodes)

    parts = [
        "<h2>dbt</h2>",
        _dbt_docs_banner(out_dir),
        "<p>Models and lineage for the factory cost dataset "
        "(manifest plus offline schema/SQL discovery).</p>",
    ]
    if catalog_note:
        parts.append(catalog_note)
    parts.append("<h2>Models</h2>")
    parts.append(_dbt_filter_toolbar(len(nodes)))
    parts.append(_dbt_model_table(nodes, by_name, test_counts))
    parts.append("<h2>Lineage</h2>")
    parts.append(
        '<p class="note">Click a node to highlight upstream and downstream lineage. '
        "Works without JavaScript as a static diagram.</p>"
    )
    parts.append(_dbt_lineage_svg(nodes, upstream, by_name))
    parts.append(_dbt_lineage_graph_json(nodes, upstream, downstream, by_id))
    parts.append(_dbt_model_details(nodes, by_name, upstream, downstream, test_names))
    return "\n".join(parts)
