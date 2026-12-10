"""Financials tab. Temporary: today's Financials, then Backlog at #forecast.

Replaced by issue #326. The backlog block is the planned-work forecast anchor.
"""
from ..components import callout, sample_badge
from ..legacy.backlog import backlog_html
from ..legacy.financials import financials_html


def render_financials(ctx):
    parts = [callout("info", "This page is being redesigned.")]
    if ctx.data_mode == "sample":
        parts.append(sample_badge())
    parts.append('<div class="legacy">')
    parts.append(financials_html(ctx.data_dir, ctx.repo_root, ctx.build_time))
    parts.append('<section id="forecast">')
    parts.append(backlog_html(ctx.data_dir))
    parts.append("</section>")
    parts.append("</div>")
    return "\n".join(parts)
