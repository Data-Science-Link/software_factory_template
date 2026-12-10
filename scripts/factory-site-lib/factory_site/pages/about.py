"""About tab. Temporary: today's Architecture content inside the new shell.

Replaced by issue #325.
"""
from ..components import callout, sample_badge
from ..legacy.architecture import architecture_html


def render_about(ctx):
    parts = [callout("info", "This page is being redesigned.")]
    if ctx.data_mode == "sample":
        parts.append(sample_badge())
    parts.append('<div class="legacy">')
    parts.append(architecture_html(ctx.repo_root, ctx.models_data, ctx.factory_md))
    parts.append("</div>")
    return "\n".join(parts)
