<!-- factory-spec v1 -->
---
spec_version: 1
issue: 30
title: 'Run end: deterministic cost capture (usage × price table) into the run record and PR'
status: approved
complexity: complex
complexity_reason: new end-of-run script plus a Python usage parser, cross-check of key spend, PR-body substitution, and a full fixture-driven test suite over several scripts
risk: high
work_type: code
model: Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo
model_override_reason: 
model_reason: 'High risk or complex work (build/fix) → Qwen3-Coder, fast non-thinking coder (issue 128)'
predicted_tokens_in: 800000
predicted_tokens_cached: 560000
predicted_tokens_out: 50000
predicted_cost_usd: 0.1780
budget_cap_usd: 1.00
price_table_version: '2026-11-02'
approved_by: michael
approved_at: '2026-11-06T15:32:49-06:00'
drafted_by: oc-spec-run
---
## Goal
`scripts/factory-run-end.sh` (plus a thin Python helper `scripts/factory-usage.py`) deterministically captures a completed run's token usage from OpenCode session storage, converts it to `actual_cost_usd` using `.factory/models.yaml` prices, cross-checks it against the Actions-only DeepInfra key spend, writes a schema-valid `factory/runs/<run_id>.json`, and rewrites only the `factory-run` block and `Cost:` line of the PR body — all without the model generating any of those numbers.

## Files
- Create: `scripts/factory-usage.py`, `scripts/factory-run-end.sh`, `scripts/test-run-end.sh`, `tests/run-end/pass-usage.json` (usage fixtures, a run-start fixture, a PR-body before/after fixture).
- Read first: `scripts/factory-run-start.py`, `scripts/factory-validate-run.py`, `.factory/schemas/run-record.schema.json`, `.factory/models.yaml`, `scripts/factory-cost.sh`, `scripts/deepinfra-cost.sh`, `scripts/opencode-capture-usage.sh`, `.factory/sketches/github/pull_request_template.md`, `tests/specs/pass-simple.md`, `scripts/test-run-start.sh` (test style).

## Acceptance Criteria
- [ ] Fixture runs produce schema-valid records whose `actual_cost_usd` matches a hand calculation shown in the PR.
- [ ] Multi-session fixture sums all sessions (tokens and requests).
- [ ] Missing usage yields `key_spend_delta` if DeepInfra key spend delta is available, else `not_measured` (never a guessed number), and cost never appears fabricated.
- [ ] Only the `factory-run` block (and `Cost:` line) of the PR body changes, shown with a before/after fixture.
- [ ] No key or token printed; `set -euo pipefail` on the shell scripts.
- [ ] A failed run with no PR still produces a valid record file for #31 to post on the issue.
- [ ] A cache-heavy run records `tokens_cached` correctly and its cost reflects cached pricing within validator tolerance.
- [ ] Bad inputs are covered: absent start state, unparseable usage, mismatched `run_id`, and key-spend unavailable each degrade to `not_measured`/`skipped_unavailable` without crashing.

## Verification
```bash
python3 -m pip install -q -r requirements-factory.txt
bash scripts/test-run-end.sh
git diff --name-only HEAD~1 | sort
```

Expected: every `test-run-end.sh` line `PASS` and a final `Results: <n> passed, 0 failed`; the changed-file list contains only `factory/specs/issue-30.md`, `scripts/factory-usage.py`, `scripts/factory-run-end.sh`, `scripts/test-run-end.sh`, and files under `tests/run-end/`.

## Out of Scope
- Gate checks and publishing to the issue (#31); the daily/weekly reconciliation feed to the financials page (#34), except computing the period reconciliation is noted under Design as a stub/extension point, not a delivered feature here.
- dbt.
- Any edit to `.github/`, `opencode.json`, `.factory/actions-security.md`, `.factory/models.yaml`, `requirements-factory.txt`, or any existing `scripts/*` (including `factory-cost.sh` and `deepinfra-cost.sh`). Any wiring of `factory-run-end.sh` into a workflow file belongs in the PR body as a fenced YAML block for Michael to add by hand.
- `factory/specs/issue-30.md`: the harness writes it; do not create or edit it.
