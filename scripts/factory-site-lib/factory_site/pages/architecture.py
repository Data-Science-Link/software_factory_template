"""Data & Architecture tab. Temporary: today's dbt page at #dbt.

Replaced by issue #327.
"""
from ..components import callout, sample_badge
from ..legacy.dbt import dbt_html


def render_architecture(ctx):
    parts = [callout("info", "This page is being redesigned.")]
    if ctx.data_mode == "sample":
        parts.append(sample_badge())
    parts.append('<div class="legacy">')
    parts.append('<section id="dbt">')
    parts.append(dbt_html(ctx.repo_root, ctx.out_dir))
    parts.append("</section>")
    parts.append("</div>")
    return "\n".join(parts)
