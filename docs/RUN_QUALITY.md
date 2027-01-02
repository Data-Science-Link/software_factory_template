# Good `/oc` run quality

A **clean run** passes the hard gates below. Diagnostics in `run-quality.md` are informational only (they do not fail a run).

**Production health** (rolling mergeable PR rate, median merged-issue cost, stay-merged rate) is computed from `factory/runs` JSON and shown on the factory site mart `rpt_production_line.json`. See [Production line metrics](#production-line-metrics).

Score a live session or a run record with:

```bash
python3 scripts/opencode-run-quality.py --session-dir "$OC_RECORD_DIR/usage" --role build
python3 scripts/opencode-run-quality.py --record tests/opencode-run-quality/record-good-build.json
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --json
python3 scripts/factory-cli.py run-quality --record tests/opencode-run-quality/record-good-build.json
```

For stay-merged revert detection when computing from a checkout:

```bash
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --repo-root . --json
```

The spec/build/fix harness writes `run-quality.md` and `run-quality.json` into the artifact directory after `opencode-run-meter.sh end`. Session exports are read from `$OC_RECORD_DIR/usage`, the same directory the failure classifier uses. Scoring never fails the worker.

## Hard gates (`good` / per-run)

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
| pass@1 / fix rounds | First push without `/oc fix` (tracked, not a hard gate) |

`tokens_out` in run records is **billed completion**: OpenCode `output` plus `reasoning` per message. `tokens_reasoning` is a breakdown only. Multi-session runs aggregate across every sanitized export in `$OC_RECORD_DIR/usage`, ordered by `info.time.created`.

## Production line metrics

Computed over non-spec run records (newest last), aligned with [#391](https://github.com/Data-Science-Link/software_factory_template/issues/391) recommendation 5 and [#413](https://github.com/Data-Science-Link/software_factory_template/issues/413).

| Metric | Definition | Target |
|---|---|---|
| Rolling 20-run mergeable PR rate | Share of the last 20 build/fix runs where outcome is `pr_opened` or `pr_updated`, `gate_passed` is true, and in-run repair attempts (`verify_repair_attempts`, `spec_repair_attempts`) are ≤ **1** | ≥ **80%** |
| Median cost per merged issue | Median of `issue_spend_to_date_usd` (or `actual_cost_usd`) on runs with optional `pr_merged: true`, one value per issue (latest run wins) | ≤ **$0.10** |
| 30-day stay-merged rate | Among runs with `pr_merged: true` and `pr_merged_at` (or `ended_at`) at least 30 days before `--as-of`, share not reverted | ≥ **95%** |

**Mergeable** means merge-ready (green required checks on the PR head) or already merged; it does not require `pass_at_1` or zero diagnostics.

**Stay-merged / reverts:** when `--repo-root` is set, reverts are approximated by scanning `git log --oneline` for subjects matching `Revert … #<pr>` (case-insensitive). Run records may set `pr_reverted: true|false` to override. Optional fields on run records: `pr_merged`, `pr_merged_at` (UTC `Z` timestamps).

After each merge, the post-merge review routine should refresh these numbers:

```bash
python3 scripts/opencode-run-quality.py --runs-dir factory/runs --repo-root .
```

Legacy JSON fields `current_streak`, `streak_target`, and `streak_met` are still emitted inside `production_line` for older readers; they are not shown in markdown output.

## What this does not decide

Live pilots still have to show whether the current role agents moved these numbers. Model refresh and plan-then-build stay joint design decisions on [#363](https://github.com/Data-Science-Link/software_factory_template/issues/363).