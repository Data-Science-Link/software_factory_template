# Good `/oc` run quality

A **good run** is Michael's Good Run Scorecard: pass@1, inside the cost and token bars, no loops, inside the agent-job time budget, and a surgical diff. The post-merge review routine retires after **10 consecutive** clean, high-quality `/oc` PRs.

Score a live session or a run record with:

```bash
python3 scripts/opencode-run-quality.py --session-dir "$OC_RECORD_DIR/usage" --role build
python3 scripts/opencode-run-quality.py --record tests/opencode-run-quality/record-good-build.json
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --streak 10
python3 scripts/factory-cli.py run-quality --record tests/opencode-run-quality/record-good-build.json
```

The spec/build/fix harness writes `run-quality.md` and `run-quality.json` into the artifact directory after `opencode-run-meter.sh end`. Session exports are read from `$OC_RECORD_DIR/usage`, the same directory the failure classifier uses. Scoring never fails the worker.

## Hard gates

| Gate | Spec | Build / fix |
|---|---|---|
| pass@1 | 0 retries (`GITHUB_RUN_ATTEMPT` / run_id attempt is 1); outcome `no_changes` | PR green on the first push (`pr_opened` + `gate_passed`); 0 fix rounds |
| Cost recorded | `cost_method` is not `not_measured` | same |
| Issue spend | ≤ $0.15 target and ≤ $1 cap | same |
| Predicted cost | actual ≤ 2× `predicted_cost_usd` when a prediction exists | same |
| Required PR checks | n/a | `pr-check` and `gitleaks` on the PR head |

A `/oc fix` round means the issue missed pass@1.

## Efficiency metrics

| Metric | Target |
|---|---|
| Output tokens (billed) | `tokens_out` ≤ 16,000 per build/fix run (sum across initial + verification-repair sessions) |

`tokens_out` in run records and the scorecard is **billed completion**: OpenCode’s per-message `output` plus `reasoning` summed for the run (from OpenCode v1.3.16 onward those fields are separate; DeepInfra bills both at the output rate). `tokens_reasoning` is kept as an informational breakdown only. Multi-session runs aggregate tokens, turns, tool calls, and duration across every sanitized session export in `$OC_RECORD_DIR/usage`, ordered by session `info.time.created` (not by `session-N.json` filename).
| Cache hit | `tokens_cached / tokens_in` ≥ 0.50 (`tokens_in` includes cached tokens) |
| Loops | No repetition loop, narration-only session, or step-cap hit |
| Agent job time | Spec ≤ 120s; build/fix ≤ 240s |
| Surgical diff | Changed paths stay inside the approved spec `## Files` list |
| Consecutive streak | 10 consecutive good runs |

Industry references used for the metric set: SWE-bench / agent pass@1, token and cache accounting, and bounded agent loops (`steps`).

## What this does not decide

Live pilots still have to show whether the current role agents moved these numbers. Reasoning-effort routing, model refresh, and plan-then-build stay joint design decisions on [#363](https://github.com/Data-Science-Link/software_factory_template/issues/363).
