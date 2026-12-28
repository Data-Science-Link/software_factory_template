# Good `/oc` run quality

A **good run** finishes the approved work, stays inside budget, and leaves a complete paper trail. The post-merge review routine retires after **10 consecutive** clean, high-quality `/oc` PRs.

Score a live session or a run record with:

```bash
python3 scripts/opencode-run-quality.py --session-dir /tmp/oc-record/usage --role build
python3 scripts/opencode-run-quality.py --record tests/run-records/pass-pr-opened.json
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --streak 10
python3 scripts/factory-cli.py run-quality --record tests/run-records/pass-pr-opened.json
```

The spec/build/fix harness writes `run-quality.md` and `run-quality.json` into the artifact directory after `opencode-run-meter.sh end`. Scoring never fails the worker.

## Hard gates

| Gate | Spec | Build / fix |
|---|---|---|
| Outcome | `no_changes` (draft posted) | `pr_opened` / `pr_updated` |
| Cost recorded | `cost_method` is not `not_measured` | same |
| Issue spend | ≤ $1 cap | same |
| Pre-spin-down gate | skipped (no PR) | `gate_passed` |
| Required PR checks | n/a | `pr-check` and `gitleaks` on the PR head |

## Efficiency metrics

These match common agent-eval measures: first-pass success, token cost, cache reuse, turn count, and latency.

| Metric | Target |
|---|---|
| First-pass success | Spec extracts, or verification + PR on attempt 1 |
| Output tokens | Spec ≤ 4,000; build/fix ≤ 20,000 |
| Cache hit | `tokens_cached / tokens_in` ≥ 0.50 once the prompt is warm (`tokens_in` ≥ 10,000) |
| Steps | Stay under the role cap in `opencode.json` (spec 14, build 28, fix 18) |
| Narration | Fail a session with ≥ 2,000 visible assistant characters and zero tool calls |
| Cost | Actual ≤ `issue_target_usd` ($0.15) |
| Consecutive streak | 10 consecutive good runs |

Industry references used for the metric set: SWE-bench / agent first-pass solve rate, token and cache accounting, and bounded agent loops (`steps`).

## What this does not decide

Live pilots still have to show whether Phase 1 role agents moved these numbers. Reasoning-effort routing, model refresh, and plan-then-build stay joint design decisions on [#363](https://github.com/Data-Science-Link/software_factory_template/issues/363).
