"""Nine-stage loop copy for the old Architecture page."""


FACTORY_LOOP_STAGES = (
    {
        "id": "idea",
        "label": "Idea",
        "description": (
            "Work is captured as a GitHub issue that states the desired outcome "
            "in one sentence."
        ),
        "inputs": "Issue title, body, and optional labels.",
        "outputs": "A tracked issue ready for factory triage.",
        "guardrails": "No secrets in issue text; one clear outcome per issue.",
    },
    {
        "id": "triage",
        "label": "Triage",
        "description": (
            "The Factory Manager classifies risk, complexity, and whether the "
            "issue is selected for a run."
        ),
        "inputs": "Open issue, labels, and backlog priority.",
        "outputs": "Risk class, complexity, and selection decision.",
        "guardrails": "Unselected issues stop; high-risk paths need human gates.",
    },
    {
        "id": "spec",
        "label": "Spec",
        "description": (
            "An approved spec defines scope, files, verification commands, and "
            "predicted cost before any build runs."
        ),
        "inputs": "Selected issue and FACTORY.md conventions.",
        "outputs": "Machine-readable spec with routing hints.",
        "guardrails": "Spec lists allowed paths; forbidden paths block the worker.",
    },
    {
        "id": "human-review",
        "label": "Human Review",
        "description": (
            "A human approves the spec (and merge plan) before standard or "
            "complex work starts."
        ),
        "inputs": "Draft spec and predicted cost.",
        "outputs": "Recorded approval on the issue or PR.",
        "guardrails": "No build on standard/complex work without approval.",
    },
    {
        "id": "build",
        "label": "Build",
        "description": (
            "A worker agent implements the spec on a feature branch and opens "
            "or updates a pull request."
        ),
        "inputs": "Approved spec, default branch, and toolchain registry.",
        "outputs": "PR with diff, verification output, and AI disclosure.",
        "guardrails": "Workers never merge; spend stays under per-issue cap.",
    },
    {
        "id": "verify",
        "label": "Verify",
        "description": (
            "CI and factory scripts run: tests, pr-check, gitleaks, and "
            "run-record gates."
        ),
        "inputs": "Head commit on the PR branch.",
        "outputs": "Green required checks or a fix loop.",
        "guardrails": "No bypass hooks; failing gates block merge.",
    },
    {
        "id": "merge",
        "label": "Merge",
        "description": (
            "Merge authority follows risk class: trivial may auto-merge; "
            "normal and high need a human product gate."
        ),
        "inputs": "Green PR, review comments, and merge authority table.",
        "outputs": "Merged commit on the default branch.",
        "guardrails": "High-risk and workflow changes need explicit human merge.",
    },
    {
        "id": "monitor",
        "label": "Monitor",
        "description": (
            "Spend, run records, and CI health are tracked against weekly and "
            "monthly budgets."
        ),
        "inputs": "Run records, dbt marts, and budget.yml caps.",
        "outputs": "Financials tab metrics and budget warnings.",
        "guardrails": "Warn threshold triggers before hard budget overrun.",
    },
    {
        "id": "feedback",
        "label": "Feedback",
        "description": (
            "Retrospectives update DECISIONS.md, routing, and the backlog for "
            "the next loop."
        ),
        "inputs": "Merged PR, actual cost vs prediction, and review notes.",
        "outputs": "New issues, spec tweaks, and documented decisions.",
        "guardrails": "Decisions stay repo-agnostic in published site copy.",
    },
)
