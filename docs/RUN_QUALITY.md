# Good `/oc` run quality

A **clean run** (counts toward the **10 consecutive** streak) passes the hard gates below. Diagnostics are reported in `run-quality.md` but do not break the streak.

Score a live session or a run record with:

```bash
python3 scripts/opencode-run-quality.py --session-dir "$OC_RECORD_DIR/usage" --role build
python3 scripts/opencode-run-quality.py --record tests/opencode-run-quality/record-good-build.json
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --streak 10
python3 scripts/factory-cli.py run-quality --record tests/opencode-run-quality/record-good-build.json
```

The spec/build/fix harness writes `run-quality.md` and `run-quality.json` into the artifact directory after `opencode-run-meter.sh end`. Session exports are read from `$OC_RECORD_DIR/usage`, the same directory the failure classifier uses. Scoring never fails the worker.

## Hard gates (streak / `good`)

| Gate | Spec | Build / fix |
|---|---|---|
| Outcome / PR | `no_changes` with harness success | `pr_opened` or `pr_updated` with `gate_passed` (required checks green on head) |
| Cost recorded | `cost_method` ≠ `not_measured` | same |
| Issue spend | actual and issue spend ≤ **$0.15** | same |
| Loops | No repetition loop, narration-only session, or identical tool-call streak | same |
| Surgical diff | n/a (always pass at session layer) | Changed paths stay inside the approved spec `## Files` list |

Harness verification repair and spec lint repair are allowed: they show up under diagnostics (`zero_retries`, `pass_at_1`) but do not fail a clean run when the PR and gates succeed ([#397](https://github.com/Data-Science-Link/software_factory_template/issues/397)).

## Diagnostics (informational)

| Metric | Typical target |
|---|---|
| Predicted cost | actual ≤ 2× `predicted_cost_usd` when a prediction exists |
| Output tokens (billed) | `tokens_out` ≤ 16,000 per build/fix run (sum across sessions) |
| Cache hit | `tokens_cached / tokens_in` ≥ 0.50 |
| Agent job time | Spec ≤ 120s; build/fix ≤ 240s |
| Step cap | Below agent `steps` limit in `opencode.json` |
| pass@1 / fix rounds | First push without `/oc fix` (tracked, not streak-breaking) |

`tokens_out` in run records is **billed completion**: OpenCode `output` plus `reasoning` per message. `tokens_reasoning` is a breakdown only. Multi-session runs aggregate across every sanitized export in `$OC_RECORD_DIR/usage`, ordered by `info.time.created`.

## What this does not decide

Live pilots still have to show whether the current role agents moved these numbers. Model refresh and plan-then-build stay joint design decisions on [#363](https://github.com/Data-Science-Link/software_factory_template/issues/363).