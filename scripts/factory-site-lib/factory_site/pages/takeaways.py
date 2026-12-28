"""Scan-first takeaways and 'why this vs. alternatives' copy.

Every figure comes from marts or factory/budget.yml. Missing data stays
missing; this module does not invent spend, run counts, or test totals.
"""
from __future__ import annotations

from ..components import compare_card, compare_grid, esc, sample_badge, section, takeaway
from ..currency import format_usd_rollup, format_usd_unit
from .financials_data import month_spend, week_spend, zero_runs

ALTERNATIVES = (
    (
        "Vs ad-hoc chat or IDE coding",
        "Work starts as a GitHub issue, then a written spec with a predicted cost, then a capped run that opens a pull request. Cost per issue is recorded.",
        "A chat thread has no repeatable loop, no spend cap, and no durable record of what changed or what it cost.",
        "A one-off local experiment that will not be merged.",
    ),
    (
        "Vs heavy multi-agent frameworks or locked-in platforms",
        "The queue is GitHub. Builds run on reusable Actions workflows with pinned callers. Model prices live in a committed table, and inference is spend-capped.",
        "A hosted agent platform adds a second bill, a vendor API, and abstractions that hide the run record.",
        "A team that already bought that platform and does not need per-issue cost accounting.",
    ),
    (
        "Vs a local GPU rig",
        "Cloud runs use rented machines and metered open-weights inference. There is no hardware bill before the first issue ships.",
        "A local rig can keep weights and prompts on hardware you control. That is a privacy and control choice, not a cost choice.",
        "You need the model and the data to stay on machines you own. See the Financials comparison for the payback hours.",
    ),
)


def alternatives_section():
    cards = "".join(compare_card(*item) for item in ALTERNATIVES)
    body = (
        '<p class="lede so-what">So what? Each card names the advantage, the usual alternative, '
        "and the case where the alternative is the better fit.</p>"
        + compare_grid(cards)
        + '<p class="source-note">Local-hardware framing matches the About takeaway: '
        '<a href="financials.html#local-ai-roi">cloud vs local on Financials</a>.</p>'
    )
    return section("alternatives", "Why this vs. alternatives", "", body)


def about_hero(name, metrics, proof_html, badge=""):
    """About still owns the proof strip ids the tests read."""
    if metrics:
        thesis = (
            "Issues in. Reviewed pull requests out. Every dollar tracked. "
            "A reader can see the cost, the human gates, and why this loop beats "
            "chat coding, a locked-in platform, or a local GPU."
        )
    else:
        thesis = (
            "Issues in. Reviewed pull requests out. Every dollar tracked. "
            "No factory runs are recorded in this build yet, so the proof strip stays empty."
        )
    return """
<header class="hero takeaway" id="takeaway">
  <p class="takeaway-kicker">Quick takeaway</p>
  <h1 class="takeaway-title">{name} runs on a software factory</h1>
  <p class="lede takeaway-thesis">{thesis}</p>
  <p class="hero-actions">
    <a class="btn" href="financials.html">See the cost dashboard</a>
    <a class="btn btn-quiet" href="#how">How it works</a>
  </p>
  <div class="proof" id="proof">{badge}{body}</div>
</header>
""".format(
        name=esc(name).replace("_", "_<wbr>"),
        thesis=esc(thesis),
        badge=badge,
        body=proof_html,
    )


def financials_takeaway(rate, budget, prs, agent_rows, weekly, sample):
    weekly_budget = float(budget.get("weekly_usd") or 0)
    monthly_budget = float(budget.get("monthly_usd") or 0)
    pr_values = [float(row.get("spend_usd") or 0) for row in prs or []]
    avg = (sum(pr_values) / len(pr_values)) if pr_values else None
    proofs = []
    if not zero_runs(agent_rows, weekly, rate):
        month = month_spend(rate)
        week = week_spend(rate)
        month_sub = (
            "of {}".format(format_usd_rollup(monthly_budget))
            if monthly_budget > 0
            else "no monthly budget set"
        )
        week_sub = (
            "of {}".format(format_usd_rollup(weekly_budget))
            if weekly_budget > 0
            else "no weekly budget set"
        )
        proofs.append(("Month to date", format_usd_rollup(month), month_sub))
        proofs.append(("This week", format_usd_rollup(week), week_sub))
        if avg is not None:
            proofs.append(("Avg per PR", format_usd_unit(avg), "from pull-request spend"))
        else:
            proofs.append(("Runs recorded", str(len(agent_rows or [])), "from the run ledger"))
    if not proofs:
        proofs = [
            ("Runs recorded", "None yet", "This build has no factory run records"),
            (
                "Monthly budget",
                format_usd_rollup(monthly_budget) if monthly_budget else "Not set",
                "from factory/budget.yml" if monthly_budget else "budget file missing or zero",
            ),
        ]
    thesis = (
        "This page shows what the factory has spent, whether that spend sits inside "
        "the written weekly and monthly budget, and what planned work would cost. "
        "The figures come from run records."
    )
    if sample:
        thesis += " This build is labeled sample data."
    badge = sample_badge() if sample else ""
    return takeaway("Spend is metered, capped, and visible", thesis, proofs[:3], badge=badge)


def architecture_takeaway(model_count, test_count, sample):
    proofs = [
        ("Cost marts", "4", "fct_agent_runs plus period, work, and model spend"),
        ("Warehouse", "DuckDB", "a file in the job, not a hosted database account"),
        ("Site", "Static", "no server and no secret required to view"),
    ]
    if test_count:
        proofs[1] = (
            "dbt tests",
            str(test_count),
            "schema tests plus singular money checks in this build",
        )
    elif model_count:
        proofs[1] = (
            "dbt models",
            str(model_count),
            "from the manifest in this build",
        )
    thesis = (
        "This repository keeps intake on GitHub, runs builds in throwaway Actions VMs, "
        "and turns every metered dollar into four dbt marts. "
        "This page is the map of that path."
    )
    if sample:
        thesis += " Sample data is labeled on the page."
    badge = sample_badge() if sample else ""
    return takeaway(
        "Why this stack: GitHub, Actions, and four dbt marts",
        thesis,
        proofs,
        badge=badge,
    )
