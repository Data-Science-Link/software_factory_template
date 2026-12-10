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


_BOX_H = 56
_LABEL_CHAR = 6.5


def _lane_origin(index):
    return 8 + index * 158


def _wide_positions():
    """Column-aligned boxes. Connected blocks share an x so edges stay straight."""
    h = _BOX_H
    y = [_lane_origin(i) + 32 for i in range(4)]
    return {
        "owner": (16, y[0], 148, h),
        "manager": (176, y[0], 168, h),
        "issues": (16, y[1], 328, h),
        "actions": (416, y[1], 156, h),
        "pr": (628, y[1], 140, h),
        "pages": (858, y[1], 166, h),
        "deepinfra": (16, y[2], 150, h),
        "opencode": (416, y[2], 156, h),
        "cursor": (760, y[2], 220, h),
        "record": (16, y[3], 150, h),
        "check": (246, y[3], 150, h),
        "dbt": (452, y[3], 140, h),
        "marts": (648, y[3], 150, h),
        "site": (854, y[3], 170, h),
    }


def _narrow_positions():
    """One column. A gutter on the right carries edges that skip a block."""
    boxes = {}
    y = 4
    last_lane = None
    for block in BLOCKS:
        if block["lane"] != last_lane:
            y += 20
            last_lane = block["lane"]
        boxes[block["id"]] = (8, y, 248, 40)
        y += 64
    return boxes, y + 8


def system_geometry(wide=True):
    """Boxes, axis-aligned edge segments, and label anchors.

    Labels use SVG text-anchor. y is the baseline. Returns
    (boxes, segments, labels, size) where size is (width, height).
    """
    if wide:
        boxes = _wide_positions()
        segments, labels = _wide_routes(boxes)
        height = _lane_origin(len(LANES) - 1) + 150
        return boxes, segments, labels, (1040, height)
    boxes, height = _narrow_positions()
    segments, labels = _narrow_routes(boxes)
    return boxes, segments, labels, (380, height)


def _wide_routes(boxes):
    segments = []
    labels = []

    def vertical(src_id, dst_id, label, side):
        src = boxes[src_id]
        dst = boxes[dst_id]
        x = src[0] + src[2] / 2.0
        y1 = src[1] + src[3]
        y2 = dst[1]
        segments.append((x, y1, x, y2))
        mid = (y1 + y2) / 2.0 + 4
        if side == "left":
            labels.append((x - 8, mid, label, "end"))
        else:
            labels.append((x + 8, mid, label, "start"))

    def horizontal(src_id, dst_id, label):
        src = boxes[src_id]
        dst = boxes[dst_id]
        y = src[1] + src[3] / 2.0
        if dst[0] >= src[0]:
            x1 = src[0] + src[2]
            x2 = dst[0]
        else:
            x1 = src[0]
            x2 = dst[0] + dst[2]
        segments.append((x1, y, x2, y))
        labels.append(((x1 + x2) / 2.0, y - 8, label, "middle"))

    vertical("owner", "issues", "selects", "left")
    vertical("manager", "issues", "specs", "right")
    horizontal("issues", "actions", "/oc run")
    horizontal("actions", "pr", "opens")
    horizontal("pr", "pages", "after merge")
    vertical("actions", "opencode", "job", "right")
    horizontal("opencode", "deepinfra", "tokens")
    vertical("deepinfra", "record", "spend", "right")
    horizontal("record", "check", "cost_check")
    horizontal("check", "dbt", "seed")
    horizontal("dbt", "marts", "marts")
    horizontal("marts", "site", "JSON")
    return segments, labels


def _narrow_routes(boxes):
    """Adjacent hops sit in the gap under a box. Skips use one right-hand gutter."""
    order = [block["id"] for block in BLOCKS]
    index = {name: pos for pos, name in enumerate(order)}
    segments = []
    labels = []
    gutter = 312
    for arrow in ARROWS:
        src = boxes[arrow["src"]]
        dst = boxes[arrow["dst"]]
        label = arrow["label"]
        hop = index[arrow["dst"]] - index[arrow["src"]]
        if hop == 1:
            x = src[0] + src[2] - 8
            y1 = src[1] + src[3]
            y2 = dst[1]
            segments.append((x, y1, x, y2))
            labels.append((x - 6, (y1 + y2) / 2.0 + 4, label, "end"))
        else:
            y1 = src[1] + src[3] / 2.0
            y2 = dst[1] + dst[3] / 2.0
            x_edge = src[0] + src[2]
            segments.append((x_edge, y1, gutter, y1))
            segments.append((gutter, y1, gutter, y2))
            segments.append((gutter, y2, dst[0] + dst[2], y2))
            labels.append((gutter + 6, y1 - 2, label, "start"))
    return segments, labels


def diagram_problems(wide=True):
    """Empty when no edge or label intersects a block, another label, or the frame."""
    boxes, segments, labels, (frame_w, frame_h) = system_geometry(wide)
    problems = []
    rects = list(boxes.items())

    def inside(x, y):
        return 2 <= x <= frame_w - 2 and 2 <= y <= frame_h - 2

    def hits_box(x0, y0, x1, y1, pad=1.5):
        left, right = sorted((x0, x1))
        top, bottom = sorted((y0, y1))
        left += pad
        right -= pad
        top += pad
        bottom -= pad
        if right <= left or bottom <= top:
            return None
        for name, (bx, by, bw, bh) in rects:
            if right > bx and left < bx + bw and bottom > by and top < by + bh:
                return name
        return None

    for x1, y1, x2, y2 in segments:
        name = hits_box(x1, y1, x2, y2)
        if name:
            problems.append("segment through {}".format(name))
        if not inside(x1, y1) or not inside(x2, y2):
            problems.append("segment outside the frame")
    label_rects = []
    for x, y, text, anchor in labels:
        width = max(1, len(text)) * _LABEL_CHAR
        height = 12
        if anchor == "middle":
            left = x - width / 2.0
        elif anchor == "end":
            left = x - width
        else:
            left = x
        top = y - 10
        rect = (left, top, width, height, text)
        for name, (bx, by, bw, bh) in rects:
            if left + width > bx and left < bx + bw and top + height > by and top < by + bh:
                problems.append("label {} hits {}".format(text, name))
        for other in label_rects:
            if (
                left + width > other[0]
                and left < other[0] + other[2]
                and top + height > other[1]
                and top < other[1] + other[3]
            ):
                problems.append("label {} hits {}".format(text, other[4]))
        if left < 2 or top < 2 or left + width > frame_w - 2 or top + height > frame_h - 2:
            problems.append("label {} outside the frame".format(text))
        label_rects.append(rect)
    return problems


def system_svg(wide=True):
    boxes, segments, labels, (width, height) = system_geometry(wide)
    if wide:
        parts = [
            '<svg class="arch-svg arch-wide" viewBox="0 0 {:.0f} {:.0f}" role="img" '
            'aria-label="Factory system architecture in four lanes">'.format(width, height)
        ]
        for index, (lane, label) in enumerate(LANES):
            y = _lane_origin(index)
            parts.append(
                '<rect class="arch-lane" x="8" y="{}" width="1024" height="142" rx="12"/>'.format(y)
            )
            parts.append(
                '<text class="arch-lane-label" x="20" y="{}">{}</text>'.format(y + 18, esc(label))
            )
    else:
        parts = [
            '<svg class="arch-svg arch-stack" viewBox="0 0 {:.0f} {:.0f}" role="img" '
            'aria-label="Factory system architecture, stacked for a narrow screen">'.format(
                width, height
            )
        ]
        last_lane = None
        for block in BLOCKS:
            if block["lane"] == last_lane:
                continue
            last_lane = block["lane"]
            label = dict(LANES).get(block["lane"], block["lane"])
            y = boxes[block["id"]][1] - 16
            parts.append(
                '<text class="arch-lane-label" x="8" y="{}">{}</text>'.format(y, esc(label))
            )
    for x1, y1, x2, y2 in segments:
        parts.append(
            '<path class="arch-arrow" d="M{:.1f},{:.1f} L{:.1f},{:.1f}"/>'.format(x1, y1, x2, y2)
        )
    for block in BLOCKS:
        x, y, w, h = boxes[block["id"]]
        parts.append(_block(block, x, y, w, h))
    for x, y, text, anchor in labels:
        parts.append(
            '<text class="arch-arrow-label" x="{:.1f}" y="{:.1f}" text-anchor="{}">{}</text>'.format(
                x, y, anchor, esc(text)
            )
        )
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
