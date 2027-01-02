"""About tab: pitch, loop, roles, and how to run the factory.

STAGES is the only copy for the loop. The SVG, the detail panel, and the
no-JS list are all rendered from it.
"""
from __future__ import annotations

from ..components import callout, card, copy_snippet, empty_state, esc, sample_badge, section, stat
from ..identity import template_link
from .about_loop import render_how
from ..currency import usd_rollup_html, usd_unit_html
from .about_metrics import (
    budget_figures,
    budget_line,
    icon_svg,
    load_marts,
    model_chips,
    money,
    percent,
    production_line_summary,
    proof_metrics,
)
from .local_ai_roi import cloud_anchor_from_dir
from .local_ai_roi_html import render_about_cloud
from .takeaways import about_hero, alternatives_section

ACTORS = (
    ("anyone", "Anyone", "c1"),
    ("manager", "Factory Manager", "c2"),
    ("opencode", "OpenCode workers", "c3"),
    ("automation", "CI and automation", "c4"),
    ("shared", "Owner and Factory Manager", "c5"),
)
_ACTOR = {item[0]: item for item in ACTORS}

# Typical cost is a band, not a measured total. Measured dollars stay in the
# proof strip and come from the marts.
STAGES = (
    {
        "id": "idea",
        "label": "Idea",
        "actor": "anyone",
        "summary": "A GitHub issue states the outcome in one sentence.",
        "who": "Anyone",
        "produces": "Issue",
        "guardrail": "One outcome per issue. No secrets in the issue text.",
        "cost": "No model spend",
    },
    {
        "id": "triage",
        "label": "Triage",
        "actor": "shared",
        "summary": "The Factory Manager rates risk and complexity. The owner selects what gets worked.",
        "who": "Owner and Factory Manager",
        "produces": "Labels and a selection decision",
        "guardrail": "Only issues marked factory:selected get a spec or a run.",
        "cost": "No model spend",
    },
    {
        "id": "spec",
        "label": "Spec",
        "actor": "manager",
        "summary": "A written plan with a predicted cost and a hard cap, before any build money is spent.",
        "who": "Factory Manager, or an OpenCode spec run",
        "produces": "Spec comment",
        "guardrail": "The build does not start from an unapproved spec.",
        "cost": "Cents",
    },
    {
        "id": "human-review",
        "label": "Human review",
        "actor": "shared",
        "summary": "The spec is approved before build money is spent.",
        "who": "The owner for high risk, or the Factory Manager for trivial and normal risk",
        "produces": "Approved spec",
        "guardrail": "High-risk specs always need the owner.",
        "cost": "No model spend",
    },
    {
        "id": "build",
        "label": "Build",
        "actor": "opencode",
        "summary": "/oc run starts a clean GitHub Actions VM that implements the spec and opens a pull request.",
        "who": "OpenCode worker on an open-weights model",
        "produces": "Pull request",
        "guardrail": "The worker does not merge, edit workflow files, or read secrets.",
        "cost": "Cents",
    },
    {
        "id": "review",
        "label": "Review",
        "actor": "manager",
        "summary": "A second look at the diff against the spec and the liability gates.",
        "who": "Factory Manager, an optional critic, and the owner for normal and high risk",
        "produces": "Review comments",
        "guardrail": "Normal and high risk are not merged on the agent's review alone.",
        "cost": "Cents, sometimes none",
    },
    {
        "id": "verify",
        "label": "Verify",
        "actor": "automation",
        "summary": "PR body check, secret scan, run-record check, and tests. Failures block merge.",
        "who": "CI gates",
        "produces": "Green or red checks",
        "guardrail": "Failing gates block merge. They are not skipped.",
        "cost": "Actions minutes",
    },
    {
        "id": "ship",
        "label": "Ship",
        "actor": "shared",
        "summary": "Merge follows the risk class.",
        "who": "Owner, or the Factory Manager for trivial risk",
        "produces": "Merged change",
        "guardrail": "Trivial work may merge after green checks. Normal and high risk need a human.",
        "cost": "No model spend",
    },
    {
        "id": "monitor",
        "label": "Monitor",
        "actor": "automation",
        "summary": "Run records feed the marts, this site rebuilds, and budgets are checked.",
        "who": "Automation",
        "produces": "The Financials page",
        "guardrail": "Numbers on this site come from those records, not from hand-entered totals.",
        "cost": "No model spend",
    },
    {
        "id": "feedback",
        "label": "Feedback",
        "actor": "shared",
        "summary": "Actual versus predicted cost and lessons update later specs, routing, and decisions.",
        "who": "Owner and Factory Manager",
        "produces": "The next issues",
        "guardrail": "A lesson becomes a new issue or a doc change. It does not rewrite the run record.",
        "cost": "No model spend",
    },
)

ROLES = (
    {
        "name": "Repo owner (human)",
        "icon": "owner",
        "summary": "Sets direction and budgets, selects the work, approves risky specs, and holds the merge gate for normal and high risk changes.",
        "stages": ("idea", "triage", "human-review", "ship", "feedback"),
        "never": "Lets an agent merge risky work.",
    },
    {
        "name": "Factory Manager",
        "icon": "manager",
        "summary": "Triages, writes and routes specs, predicts cost, starts runs, reviews pull requests, and reports spend.",
        "stages": ("triage", "spec", "human-review", "review", "monitor", "feedback"),
        "never": "Decides product questions, or merges normal and high risk work alone.",
    },
    {
        "name": "OpenCode workers",
        "icon": "workers",
        "summary": "Draft specs and build the change in a fresh VM, on the cheapest capable open-weights model.",
        "stages": ("spec", "build"),
        "never": "Merge, edit workflow files, or read secrets.",
        "chips": True,
    },
    {
        "name": "Cursor cloud agents",
        "icon": "cloud",
        "summary": "Stronger models for larger or backup work, including building the factory itself, in a cloud sandbox with no secrets.",
        "stages": ("build",),
        "never": "Merge, or touch owner-only paths.",
    },
    {
        "name": "CI gates",
        "icon": "gates",
        "summary": "Automatic checks every pull request must pass: PR body rules, secret scanning, run-record validation, tests, and spend guards.",
        "stages": ("verify",),
        "never": "Skipped. Failing gates block merge.",
    },
)



def _doc(ctx, path):
    return template_link(path, ctx.repo_root, identity=ctx.identity)


def _proof_html(metrics, production=None):
    if not metrics:
        return ""
    tiles = [
        stat("Spent to date", usd_rollup_html(metrics["spend"]), value_html=True),
        stat("Runs", str(metrics["runs"])),
        stat("Average per run", usd_unit_html(metrics["avg"]), value_html=True),
    ]
    if metrics.get("share") is None:
        tiles.append(stat("At or under target", "Not recorded", "No issue rows in the compliance mart"))
    else:
        sub = "{} of {} listed issues".format(metrics["under"], metrics["issues"])
        if metrics.get("target") is not None:
            sub += " ≤ {}".format(money(metrics["target"]))
        tiles.append(stat("At or under target", percent(metrics["share"]), sub))
    if production and production.get("mergeable_rate") is not None:
        window = production.get("rolling_window") or 20
        tiles.append(
            stat(
                "Mergeable PR rate",
                percent(production["mergeable_rate"]),
                "Rolling {} build runs (see RUN_QUALITY.md)".format(window),
            )
        )
    if production and production.get("median_merged_cost") is not None:
        tiles.append(
            stat(
                "Median merged-issue cost",
                money(production["median_merged_cost"]),
                "From run records with pr_merged",
            )
        )
    return '<div class="stat-row">{}</div>'.format("".join(tiles))


def _hero(ctx, name, metrics, production=None):
    badge = sample_badge() if ctx.data_mode == "sample" else ""
    if metrics:
        body = _proof_html(metrics, production)
    else:
        body = empty_state(
            "No factory runs recorded yet.",
            "Your first run will show up here.",
            ("#try", "Try it"),
        )
    return about_hero(name, metrics, body, badge)


def _why(ctx, metrics, figures):
    if metrics:
        cost_proof = "<p class=\"proof-line\">{} average per run, {} runs recorded</p>".format(
            usd_unit_html(metrics["avg"]), esc(metrics["runs"]),
        )
    else:
        cost_proof = '<p class="proof-line"><a href="financials.html">No runs recorded yet.</a></p>'
    chips = model_chips(ctx.models_data)
    if chips:
        # Chips sit in a full-width row so a narrow card does not grow to their
        # wrapped height. They are still the data-driven proof for this card.
        model_proof = '<p class="proof-line">Prices per million tokens, from the committed price table.</p>'
        chip_row = '<div class="chip-strip">{}</div>'.format(chips)
    else:
        model_proof = '<p class="proof-line"><a href="{}">Price table</a></p>'.format(
            esc(_doc(ctx, ".factory/models.yaml"))
        )
        chip_row = ""
    cloud_proof = '<p class="proof-line"><a href="{}">What a cloud run limits</a></p>'.format(
        esc(_doc(ctx, ".factory/actions-security.md"))
    )
    line = budget_line(figures)
    if line:
        budget_proof = '<p class="proof-line">{}</p>'.format(esc(line))
    else:
        budget_proof = '<p class="proof-line"><a href="{}">Budget file</a></p>'.format(
            esc(_doc(ctx, "factory/budget.yml"))
        )
    cards = (
        ("Know what every change costs", "cost",
         "Each run is metered from its token counts and a committed price table, then cross-checked against the provider's own spend, so cost per issue is a fact, not a guess.",
         cost_proof),
        ("Open-weights models, in parallel", "parallel",
         "The cheapest model that can do the job is chosen by written rules, and many issues can run at the same time on rented runners. No GPU to buy and no model lock-in.",
         model_proof),
        ("Cloud runs, not local agents", "cloud",
         "Work happens in throwaway cloud machines with narrow tokens and no access to anyone's laptop. That limits the damage an agent can do if it is tricked into running a command like curl that could send local files or keys elsewhere.",
         cloud_proof),
        ("A cost-control tool, not just a ledger", "control",
         "Weekly and monthly budgets, a per-issue target and cap, and a forecast for planned work keep spend low and visible before it happens.",
         budget_proof),
    )
    parts = []
    for title, icon, sentence, proof in cards:
        body = "{}<p>{}</p>{}".format(icon_svg(icon), esc(sentence), proof)
        parts.append(card(title, body))
    anchor = cloud_anchor_from_dir(getattr(ctx, "data_dir", None))
    cloud = render_about_cloud(anchor, ctx.data_mode == "sample")
    body = '{}<div class="why-grid">{}</div>{}'.format(cloud, "".join(parts), chip_row)
    return section(
        "why",
        "Why this approach",
        "So what? These cards are the reasons the loop exists: metered cost, cheap parallel models, cloud isolation, and written budgets.",
        body,
    )




def _stage_dots(ids):
    by_id = {stage["id"]: stage for stage in STAGES}
    dots = []
    for stage_id in ids:
        stage = by_id[stage_id]
        color = "--{}".format(_ACTOR[stage["actor"]][2])
        dots.append(
            '<button type="button" class="dot" data-stage="{sid}" style="background:var({color})" aria-label="Show stage {label}"><span class="visually-hidden">{label}</span></button>'.format(
                sid=esc(stage_id), color=color, label=esc(stage["label"]),
            )
        )
    return '<div class="owns">Owns stages {}</div>'.format("".join(dots))


def _who(ctx):
    chips = model_chips(ctx.models_data)
    cards = []
    chip_row = ""
    for role in ROLES:
        extra = ""
        if role.get("chips"):
            if chips:
                extra = '<p class="proof-line">Open-weights models and prices, per million tokens.</p>'
                chip_row = '<div class="chip-strip">{}</div>'.format(chips)
            else:
                extra = '<p class="proof-line"><a href="{}">Price table</a></p>'.format(
                    esc(_doc(ctx, ".factory/models.yaml"))
                )
        body = "{icon}<p>{summary}</p>{dots}<p class=\"never\">Never: {never}</p>{extra}".format(
            icon=icon_svg(role["icon"]),
            summary=esc(role["summary"]),
            dots=_stage_dots(role["stages"]),
            never=esc(role["never"]),
            extra=extra,
        )
        cards.append('<div tabindex="0">{}</div>'.format(card(role["name"], body)))
    body = '<div class="role-grid">{}</div>{}'.format("".join(cards), chip_row)
    return section("who", "Who does what", "", body)


def _try(ctx):
    url = (ctx.identity or {}).get("url") or ""
    issue_link = ""
    if url:
        issue_link = '<p><a href="{}">Open a new issue</a></p>'.format(
            esc(url.rstrip("/") + "/issues/new/choose")
        )
    steps = (
        ("File an issue.", "One sentence of outcome.", issue_link, ""),
        ("Ask for a spec.", "Comment on the issue. A low-cost model drafts a plan with a predicted cost.", "", "/oc spec"),
        ("Approve the spec.", "The owner, or the Factory Manager for low-risk work, approves it. High-risk specs always need the owner.", "", ""),
        ("Run it.", "GitHub Actions starts a clean VM, builds the change, and opens a pull request.", "", "/oc run"),
        ("Review the pull request.", "Checks run automatically, and the pull request shows the run's cost.", "", ""),
        ("Merge and watch the cost land.", "After merge, the run record flows into the Financials tab on the next site build.", "", ""),
    )
    items = []
    for title, line, extra, snippet in steps:
        block = ""
        if snippet:
            block = copy_snippet(snippet, "Issue comment")
        items.append("<li><h3>{}</h3><p>{}</p>{}{}</li>".format(esc(title), esc(line), extra, block))
    mock = (
        '<aside class="mock"><p class="mock-kicker">Step 4, on the issue</p>'
        '<div class="mock-bubble"><code>/oc run</code></div>'
        "<p>A clean virtual machine builds the change and opens a pull request.</p></aside>"
    )
    body = '<div class="try-layout"><ol class="steps">{}</ol>{}</div>'.format("".join(items), mock)
    return section("try", "Try it", "Six steps from an issue to a cost on the dashboard.", body)


def _deeper(ctx):
    cards = [
        card(
            "Financials",
            "<p>Spend against the budget, cost by model and issue, and the forecast for planned work.</p>",
            href="financials.html",
        ),
        card(
            "Data and Architecture",
            "<p>How the factory is put together, and how the marts track the cost.</p>",
            href="architecture.html",
        ),
        card(
            "Method docs",
            '<p>The roles, the loop, and how to attach the factory to a repository.</p><p><a href="{factory}">How the factory runs</a> · <a href="{adopt}">Adopting it</a></p>'.format(
                factory=esc(_doc(ctx, ".factory/FACTORY.md")),
                adopt=esc(_doc(ctx, "ADOPTING.md")),
            ),
        ),
    ]
    return section("deeper", "Go deeper", "", '<div class="deeper-grid">{}</div>'.format("".join(cards)))


def render_about(ctx):
    name = ((getattr(ctx, "identity", None) or {}).get("name")) or "this repository"
    marts = load_marts(getattr(ctx, "data_dir", None))
    metrics = proof_metrics(marts)
    production = production_line_summary(marts)
    figures = budget_figures(marts, ctx.repo_root)
    callout_text = (
        "This is the dashboard for financial management of {name}'s software factory. "
        "Use it to see what the factory costs and what it will cost, and to understand "
        "how the factory is used and how to use it."
    ).format(name=name)
    parts = [
        '<link rel="stylesheet" href="assets/about.css">',
        '<div class="about">',
        _hero(ctx, name, metrics, production),
        '<div id="what">{}</div>'.format(callout("info", callout_text)),
        alternatives_section(),
        _why(ctx, metrics, figures),
        render_how(STAGES, ACTORS),
        _who(ctx),
        _try(ctx),
        _deeper(ctx),
        "</div>",
        '<script src="assets/about.js" defer></script>',
    ]
    return "\n".join(parts)
