"""Deterministic inline SVGs for the Data & Architecture page."""
from __future__ import annotations

from ..components import esc
from .architecture_data import (
    ARROWS,
    BLOCKS,
    LANES,
    LAYERS,
    PIPELINE,
    feeds_of,
    layer_of,
)

_NS = 'xmlns="http://www.w3.org/2000/svg"'


def _lane_index(lane):
    for index, item in enumerate(LANES):
        if item[0] == lane:
            return index
    return 0


def _wide_box(block):
    lane = _lane_index(block["lane"])
    mates = [item for item in BLOCKS if item["lane"] == block["lane"]]
    index = mates.index(block)
    count = len(mates)
    y = 18 + lane * 128
    gap = 16
    width = (1000 - 32 - gap * (count - 1)) / count
    x = 16 + index * (width + gap)
    return x, y + 28, width, 72


def system_svg(wide=True):
    boxes = {}
    parts = []
    if wide:
        height = 18 + len(LANES) * 128
        parts.append(
            '<svg class="arch-svg arch-wide" viewBox="0 0 1000 {}" role="img" '
            'aria-label="Factory system architecture in four lanes">'.format(height)
        )
        for index, (lane, label) in enumerate(LANES):
            y = 18 + index * 128
            parts.append(
                '<rect class="arch-lane" x="8" y="{}" width="984" height="118" rx="12"/>'.format(y)
            )
            parts.append(
                '<text class="arch-lane-label" x="20" y="{}">{}</text>'.format(y + 18, esc(label))
            )
        for block in BLOCKS:
            x, y, w, h = _wide_box(block)
            boxes[block["id"]] = (x, y, w, h)
            parts.append(_block(block, x, y, w, h))
    else:
        height = 24 + len(BLOCKS) * 76 + len(LANES) * 22
        parts.append(
            '<svg class="arch-svg arch-stack" viewBox="0 0 360 {}" role="img" '
            'aria-label="Factory system architecture, stacked for a narrow screen">'.format(height)
        )
        last_lane = None
        y = 8
        for block in BLOCKS:
            if block["lane"] != last_lane:
                label = dict(LANES).get(block["lane"], block["lane"])
                parts.append(
                    '<text class="arch-lane-label" x="8" y="{}">{}</text>'.format(y + 14, esc(label))
                )
                y += 22
                last_lane = block["lane"]
            boxes[block["id"]] = (8, y, 344, 48)
            parts.append(_block(block, 8, y, 344, 48))
            y += 76
    for arrow in ARROWS:
        if arrow["src"] in boxes and arrow["dst"] in boxes:
            parts.append(_arrow(boxes[arrow["src"]], boxes[arrow["dst"]], arrow["label"], wide))
    parts.append("</svg>")
    return "".join(parts)


def _block(block, x, y, w, h):
    title = block["title"]
    cx = x + w / 2
    cy = y + h / 2 + 4
    return (
        '<a class="arch-block-link" href="#arch-{id}" data-arch-block="{id}">'
        '<rect class="arch-block" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8"/>'
        '<text class="arch-block-label" x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle">{title}</text>'
        "</a>"
    ).format(
        id=esc(block["id"]), x=x, y=y, w=w, h=h, cx=cx, cy=cy, title=esc(title),
    )


def _center(box):
    x, y, w, h = box
    return x + w / 2, y + h / 2


def _arrow(src, dst, label, wide):
    x1, y1 = _center(src)
    x2, y2 = _center(dst)
    # Leave the boxes: start at the edge facing the target.
    if abs(y2 - y1) > abs(x2 - x1):
        y1 = src[1] + src[3] if y2 > y1 else src[1]
        y2 = dst[1] if y2 > y1 else dst[1] + dst[3]
    else:
        x1 = src[0] + src[2] if x2 > x1 else src[0]
        x2 = dst[0] if x2 > x1 else dst[0] + dst[2]
    mx = (x1 + x2) / 2
    my = (y1 + y2) / 2
    path = "M{:.1f},{:.1f} C{:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}".format(
        x1, y1, x1, my, x2, my, x2, y2
    )
    if not wide and abs(x2 - x1) < 8:
        path = "M{:.1f},{:.1f} L{:.1f},{:.1f}".format(x1, y1, x2, y2)
    return (
        '<path class="arch-arrow" d="{path}"/>'
        '<text class="arch-arrow-label" x="{mx:.1f}" y="{my:.1f}">{label}</text>'
    ).format(path=path, mx=mx, my=my - 4, label=esc(label))


def pipeline_svg(wide=True):
    count = len(PIPELINE)
    if wide:
        width = 1000
        box_w = (width - 24 - 12 * (count - 1)) / count
        parts = [
            '<svg class="pipe-svg pipe-wide" viewBox="0 0 1000 118" role="img" '
            'aria-label="How a run record becomes a number on the site">'
        ]
        for index, step in enumerate(PIPELINE):
            x = 12 + index * (box_w + 12)
            parts.append(_pipe_box(step, x, 28, box_w, 72))
            if index:
                x1 = 12 + (index - 1) * (box_w + 12) + box_w
                parts.append(
                    '<path class="arch-arrow" d="M{:.1f},64 L{:.1f},64"/>'.format(x1, x)
                )
        parts.append("</svg>")
        return "".join(parts)
    parts = [
        '<svg class="pipe-svg pipe-stack" viewBox="0 0 360 {}" role="img" '
        'aria-label="How a run record becomes a number on the site, stacked">'.format(
            16 + count * 64
        )
    ]
    for index, step in enumerate(PIPELINE):
        y = 8 + index * 64
        parts.append(_pipe_box(step, 8, y, 344, 52))
        if index:
            parts.append(
                '<path class="arch-arrow" d="M180,{:.1f} L180,{:.1f}"/>'.format(y - 12, y)
            )
    parts.append("</svg>")
    return "".join(parts)


def _pipe_box(step, x, y, w, h):
    return (
        '<g><rect class="arch-block" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8"/>'
        '<text class="arch-block-label" x="{cx:.1f}" y="{y1:.1f}" text-anchor="middle">{title}</text>'
        '<text class="arch-sub" x="{cx:.1f}" y="{y2:.1f}" text-anchor="middle">{sub}</text></g>'
    ).format(
        x=x, y=y, w=w, h=h, cx=x + w / 2, y1=y + h * 0.42, y2=y + h * 0.72,
        title=esc(step["title"]), sub=esc(step["sub"]),
    )


def lineage_svg(nodes, upstream, by_id, wide=True):
    columns = {layer: [] for layer in LAYERS}
    columns["site"] = []
    seen_sites = []
    for node in nodes:
        layer = layer_of(node)
        if layer not in columns:
            layer = "marts"
        columns[layer].append(node)
        if layer == "marts":
            feed = feeds_of(node.get("name") or "", "marts") or "unmapped"
            if feed not in seen_sites:
                seen_sites.append(feed)
    for layer in columns:
        if layer != "site":
            columns[layer].sort(key=lambda n: n.get("name") or "")
    columns["site"] = seen_sites
    order = ("seed", "staging", "marts", "site")
    positions = {}
    if wide:
        col_w, gap_x, node_h, gap_y = 190, 40, 26, 8
        max_rows = max(len(columns[key]) for key in order)
        height = 36 + max(1, max_rows) * (node_h + gap_y) + 8
        width = 16 + len(order) * col_w + (len(order) - 1) * gap_x
        parts = [
            '<svg class="dbt-lineage" id="dbt-lineage" viewBox="0 0 {:.0f} {:.0f}" '
            'role="img" aria-label="dbt lineage from seed to the site section each mart feeds">'.format(
                width, height
            )
        ]
        node_parts = []
        for col, layer in enumerate(order):
            x = 16 + col * (col_w + gap_x)
            parts.append(
                '<text class="lineage-col" x="{:.1f}" y="16" text-anchor="middle">{}</text>'.format(
                    x + col_w / 2, esc(layer)
                )
            )
            for row, item in enumerate(columns[layer]):
                y = 28 + row * (node_h + gap_y)
                positions[_key(item)] = (x, y, col_w, node_h, item)
                node_parts.append(_node(item, x, y, col_w, node_h, layer))
    else:
        node_h, gap_y = 32, 6
        bands = []
        y = 8
        for layer in order:
            y += 20
            row_h = 0
            col_count = 1 if layer != "marts" else 2
            box_w = (344 - 8 * (col_count - 1)) / col_count
            for row, item in enumerate(columns[layer]):
                cx = row % col_count
                cy = row // col_count
                x = 8 + cx * (box_w + 8)
                ny = y + cy * (node_h + gap_y)
                positions[_key(item)] = (x, ny, box_w, node_h, item)
                row_h = max(row_h, (cy + 1) * (node_h + gap_y))
            bands.append((layer, y - 16, row_h or node_h))
            y += row_h or node_h
        parts = [
            '<svg class="dbt-lineage lineage-stack" viewBox="0 0 360 {:.0f}" role="img" '
            'aria-label="dbt lineage, stacked by layer">'.format(y + 8)
        ]
        for layer, label_y, _h in bands:
            parts.append(
                '<text class="lineage-col" x="8" y="{:.1f}">{}</text>'.format(label_y, esc(layer))
            )
        node_parts = []
        for key, (x, ny, box_w, nh, item) in positions.items():
            layer = "site" if isinstance(item, str) else layer_of(item)
            if layer not in LAYERS:
                layer = "marts"
            node_parts.append(_node(item, x, ny, box_w, nh, layer))
    edges = []
    for node in nodes:
        uid = node.get("unique_id")
        name = node.get("name") or ""
        if name not in positions and uid not in positions:
            pass
        src_key = name
        for parent_id in upstream.get(uid) or []:
            parent = by_id.get(parent_id)
            if not parent:
                continue
            parent_name = parent.get("name") or ""
            if src_key in positions and parent_name in positions:
                edges.append(_edge(positions[parent_name], positions[src_key], parent_name, name))
        feed = feeds_of(name, layer_of(node))
        if feed and feed in positions and name in positions:
            edges.append(_edge(positions[name], positions[feed], name, "site:" + feed))
    parts.extend(edges)
    parts.extend(node_parts)
    parts.append("</svg>")
    return "".join(parts)


def _key(item):
    if isinstance(item, str):
        return item
    return item.get("name") or ""


def _node(item, x, y, w, h, layer):
    if isinstance(item, str):
        name = item
        href = "#dbt"
        model = "site:" + item
        label = item
    else:
        name = item.get("name") or ""
        href = "#model-" + name
        model = name
        label = name if len(name) <= 24 else name[:22] + "..."
    return (
        '<a class="dbt-lineage-node layer-{layer}" href="{href}" data-model="{model}" '
        'data-layer="{layer}" aria-label="{name}">'
        '<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="6"/>'
        '<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle">{label}</text></a>'
    ).format(
        layer=esc(layer), href=esc(href), model=esc(model), name=esc(name),
        x=x, y=y, w=w, h=h, cx=x + w / 2, cy=y + h / 2 + 4, label=esc(label),
    )


def _edge(src, dst, from_name, to_name):
    same_column = abs(src[0] - dst[0]) < 2
    if same_column:
        x1 = src[0] + src[2]
        y1 = src[1] + src[3] / 2
        x2 = dst[0] + dst[2]
        y2 = dst[1] + dst[3] / 2
        bulge = 22
        path = "M{:.1f},{:.1f} C{:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}".format(
            x1, y1, x1 + bulge, y1, x2 + bulge, y2, x2, y2
        )
    else:
        x1 = src[0] + src[2]
        y1 = src[1] + src[3] / 2
        x2 = dst[0]
        y2 = dst[1] + dst[3] / 2
        mx = (x1 + x2) / 2
        path = "M{:.1f},{:.1f} C{:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}".format(
            x1, y1, mx, y1, mx, y2, x2, y2
        )
    return (
        '<path class="dbt-lineage-edge" data-from="{}" data-to="{}" d="{}"/>'.format(
            esc(from_name), esc(to_name), path
        )
    )
