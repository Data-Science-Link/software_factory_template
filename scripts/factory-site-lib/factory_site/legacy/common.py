"""Shared helpers used by more than one legacy renderer. Deleted with the last legacy page."""

import html
import json
import re
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[3]
TEMPLATE_ROOT = SCRIPTS_DIR.parent
ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"


def legacy_asset(name):
    return (ASSETS_DIR / name).read_text(encoding="utf-8")


def esc(value):
    return html.escape(str(value), quote=True)


def format_currency(value):
    """Format a numeric value as currency."""
    return f"${value:,.4f}" if value else "$0.0000"


def format_percentage(value):
    """Format a numeric value as percentage."""
    return f"{value:.1f}%" if value else "0.0%"


def load_models(repo_root):
    """Load .factory/models.yaml. Missing keys fail softly (empty result)."""
    path = Path(repo_root) / ".factory" / "models.yaml"
    if not path.is_file():
        return {}
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def section_from_markdown(text, heading):
    """Return the markdown text under a `## heading`, or None if not found."""
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("## "):
            candidate = line.lstrip("# ").strip()
            if candidate == heading:
                start = i
                break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break
    return "\n".join(lines[start + 1:end]).strip()


def parse_markdown_table(text):
    """Parse a markdown table into a list of row lists (first row is the header)."""
    if not text:
        return []
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
    return rows


def numbered_steps(text):
    """Extract numbered loop steps as (number, full_line) sorted by number."""
    steps = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", stripped)
        if m:
            steps.append((int(m.group(1)), stripped))
    steps.sort(key=lambda x: x[0])
    return steps


def strip_markdown(text):
    """Remove inline markdown markers (bold `**`, code backticks) from a string."""
    text = re.sub(r"\*\*(.*?)\*\*", r"\1", str(text))
    text = re.sub(r"`([^`]*)`", r"\1", text)
    return text


def repo_agnostic_copy(text):
    """Replace template-repo owner/bot names with role labels for the public site."""
    text = str(text)
    text = re.sub(r"\bMichael's\b", "the owner's", text)
    text = re.sub(r"\bMichael\b", "the owner", text)
    text = re.sub(r"\bGrok Bot\b", "the Factory Manager", text)
    return text


def render_inline_markdown(text, agnostic=False):
    """Render `**bold**` and `code` as HTML; escape everything else."""
    if agnostic:
        text = repo_agnostic_copy(text)
    text = str(text)
    parts = []
    pos = 0
    for m in re.finditer(r"\*\*(.+?)\*\*|`([^`]+)`", text):
        if m.start() > pos:
            parts.append(esc(text[pos:m.start()]))
        if m.group(1) is not None:
            parts.append("<strong>{}</strong>".format(esc(m.group(1))))
        else:
            parts.append("<code>{}</code>".format(esc(m.group(2))))
        pos = m.end()
    if pos < len(text):
        parts.append(esc(text[pos:]))
    return "".join(parts) if parts else esc(text)


def render_table(rows, agnostic=False):
    if not rows:
        return ""
    out = ["<table><thead><tr>"]
    for cell in rows[0]:
        out.append("<th>{}</th>".format(render_inline_markdown(cell, agnostic=agnostic)))
    out.append("</tr></thead><tbody>")
    for row in rows[1:]:
        out.append("<tr>")
        for i, cell in enumerate(row):
            tag = "th" if i == 0 else "td"
            out.append(
                "<{}>{}</{}>".format(
                    tag, render_inline_markdown(cell, agnostic=agnostic), tag
                )
            )
        out.append("</tr>")
    out.append("</tbody></table>")
    return "\n".join(out)


def render_copyable_codeblock(command, block_id):
    """Architecture quickstart row with a one-click copy control."""
    return (
        '<div class="codeblock-wrap">'
        '<pre class="codeblock"><code id="{}">{}</code></pre>'.format(
            esc(block_id), esc(command)
        )
        + '<button type="button" class="copy-btn" data-copy-source="{}" '
        'aria-label="Copy command to clipboard">Copy</button>'.format(esc(block_id))
        + "</div>"
    )


def placeholder_html(tab_name):
    return (
        "<h2>{}</h2>\n".format(esc(tab_name))
        + '<div class="placeholder"><p>This tab is not available yet. It will be '
        'filled in by a later sub-issue.</p></div>'
    )


def _load_budget(repo_root):
    budget_path = Path(repo_root) / "factory" / "budget.yml"
    try:
        with open(budget_path, encoding="utf-8") as fh:
            budget_data = yaml.safe_load(fh) or {}
    except (OSError, yaml.YAMLError):
        budget_data = {}
    return budget_data


def _load_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError, TypeError):
        return None


def _json_script_payload(data):
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True)
    return payload.replace("</", "<\\/")
