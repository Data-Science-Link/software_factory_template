# Software Factory

Copy this whole folder into a repo as `.factory/`. Works with any model or chat product. System of record: **GitHub**.

## 20-second pitch

Work enters as a GitHub issue. Michael **selects** what gets worked (`factory:selected`). The **Factory Manager** writes a spec; a **GitHub Actions** run on **DeepInfra** does the build; humans gate normal/high risk. Skills and decisions live here so the next agent can continue without the chat.

**Words:** **Complexity** is `simple | standard | complex` (picks the model). **Risk class** is `trivial | normal | high` (sets the merge gate). When Michael says "medium or high complexity" that means **standard or complex**; "medium or high risk" means **normal or high**.

For a short "how do I use this?" path (person or agent) and the new-repo setup checklist, see [`ADOPTING.md`](../ADOPTING.md) and [`docs/SETUP.md`](../docs/SETUP.md). Pinning a product repo to a release tag is planned (#156).

## Triggers

| Trigger | What happens |
|---|---|
| **New / open GitHub issue** | **Intake** only — a valid work item with a one-sentence outcome. Most issues stop here. Coordinator handoff: `skills/intake-from-coordinator.md` files/refines the issue, then hands off to the Factory Manager. |
| **`factory:selected` label** (Michael) or **"select #N"** to Grok Bot | **Selection** — only selected issues get a spec and an Actions run. Not every issue becomes agent work. |
| **`/oc run`** on a selected issue (owner account only) | **Run** — GitHub Actions spins up a worker (OpenCode + DeepInfra) from the approved spec; see `.factory/VISION.md`. |
| **Message to project coordinator** | Start of the **production line** (same as a new issue path above). Coordinator = chief of staff, project lead bot, or any designated intake agent — not chat-as-queue. |

Chat alone is never the work item. The issue is.

**Rule:** Only issues with `factory:selected` get a spec or an Actions run. Epic/build work on the factory itself (e.g. Cursor cloud agents on child issues) follows the issue's scope; project issues use selection + spec + `/oc run` by default.

## Roles

| Role | Who / what | Does | Never |
|---|---|---|---|
| **CEO** | Michael (human owner) | Vision, chooses which issues get worked (`factory:selected`), spec approval for standard/complex work, product gate for **normal** and **high** risk PRs, budgets | Configures the line repeatedly; relays notes between bots by hand |
| **Factory Manager** | Grok Bot (one bot per repo; Cursor plan) | Michael's single contact: triage, **writes specs**, routes model and predicted cost, starts runs (`/oc`), **Factory review** on PRs, records approvals on the PR body, merges within authority, weekly spend report, watches failed gates — see `skills/factory-loop.md` | Decides product questions; merges normal/high without Michael; turns on on-demand spend |
| **Compute (CPU + VM)** | GitHub Actions runners (`ubuntu-latest`) | Clean VM per run: hosts the harness, cost capture, **pre-spin-down gate**, then disappears | Holds state between runs; merges |
| **Inference** | DeepInfra | Low-cost model tokens for worker runs | Sees the repo beyond what the harness sends |
| **System of record** | This GitHub repo | `.factory/` method, issues, `factory/specs/`, PR template + `pr-check`, security guardrails, `factory/runs/`, financials | — |
| **Worker** | Harness on Actions (OpenCode + a DeepInfra model) | Executes one approved spec on a branch; fills the PR template; opens or updates the PR | Merges; edits `.github/workflows/`; reads or prints secrets |
| **Coordinator** (optional) | Intake bot / chief of staff | Chat → issue → hand off to Factory Manager | Builds |
| **Giver** (optional, recommended) | One bot per repo | Asks ledger, drafts decisions, healthy challenge — `skills/giver.md` | Builds, merges, approves, spends |

Cursor cloud agents stay a **backup harness** and build the factory epic itself; they are not the default worker for selected project issues (Actions + DeepInfra is). Local open-weights on the desktop is an optional fallback — `skills/local-open-weights-run.md`.

## Loop

Cloud factory path (selected issues). Detail: `.factory/VISION.md` §4.

1. **Intake** — GitHub issue with a one-sentence outcome (coordinator handoff or native issue). Most issues stop here.
2. **Selection** — Michael adds `factory:selected` or tells Grok Bot "select #N". Only selected issues continue.
3. **Spec** — Factory Manager writes the spec from `.factory/templates/spec.md` (template content lands with the spec-template issue), or posts `/oc spec [guidance]` on the issue (#78, `.github/workflows/opencode-spec.yml`): a read-only worker on DeepSeek V4 Pro for high-risk issues (models.yaml rule 2) or Qwen3-Coder otherwise (rule 9), set by the script, drafts it, `scripts/opencode-spec-draft.py` fills status, model, predicted cost and the reviewer line and runs the checks, and the workflow posts a **draft** comment (`<!-- factory-spec-draft v1 -->`, `status: draft`), or a "no draft" note listing what failed, always with the spec run's cost and link. Review and approval: Grok Bot for trivial and normal risk, Michael for high (step 5). The owner posts the approved copy with `python3 scripts/factory-approve-spec.py <issue> <draft URL> --approved-by grok-bot|michael` (`michael` required for high risk); `/oc` never reads a draft. Approved spec lives as a spec comment on the issue; the run commits `factory/specs/issue-<N>.md` in its PR. The harness writes that file as an exact copy of the approved comment (the worker never copies it, and any worker edit is overwritten), and publish re-fetches the comment and refuses a PR whose spec file differs (#75; without `issues: read` on the publish job it checks job A's validated copy instead and says so). `scripts/factory-spec-check.py` rejects escaped quotes (`\"`) in front matter. Put the Verification commands in one `bash` fenced block under `## Verification`: the harness runs that block itself (below).
4. **Classify** — Complexity (`simple | standard | complex` + reason), risk class (`trivial | normal | high`), model (`.factory/models.yaml` when present), predicted cost. Split before run if predicted cost exceeds $1. **Human gate** (split, over-target spend, model/routing): **Recommendation** + **Why** (below).
5. **Spec approval** — by risk class (Michael, 2026-11-02): Grok Bot reviews and approves **trivial** and **normal** risk specs (`approved_by: grok-bot`); **high** risk goes to Michael (`approved_by: michael`). **Human gate** when escalating to the owner: **Recommendation** + **Why**.
6. **Run** — `/oc run` on the issue: Actions worker on DeepInfra executes the spec. Job A (`scripts/opencode-build-context.py`) gives the worker the issue body, the latest **owner** spec comment with `status: approved` (validated; a malformed one stops the run) and recent owner comments, as data. A short `/oc` comment is enough. The prompt carries the scan's path policy (`scripts/opencode-artifact-scan.sh --list-rules`, the single source of truth): the worker may add new hyphenated scripts directly under `scripts/` and may edit the content of existing scripts except the protected spend/security list below (deletes, renames and chmod of any existing script stay forbidden); it may edit `.factory/` docs except the owner-only `.factory/actions-security.md` and `.factory/models.yaml`; `factory/budget.yml` (the site budgets, #56) is owner-only so workers can't change their own budget; it may only add lines to `.gitignore` files; `.github/`, `opencode.json`, `requirements-factory.txt` (owner-only dependency pins), other dot-paths, archives, `gitleaks_*`, symlinks and binaries stay forbidden. A patch that breaks any rule is discarded whole. The worker's shell runs only a few git commands (`opencode.json`), because the DeepInfra key is in its environment. After the worker finishes, `scripts/opencode-verify.sh` runs the spec's Verification `bash` block on a scratch copy of the base plus the patch, as a separate unprivileged user with an empty environment (no tokens or keys, network not blocked, time-capped to fit the job), and saves the output as `evidence.md` (#76, #80). Publish pastes into the PR body: the run facts, a `Gate:` line and the ticked Risk class box from the spec front matter (unknown → high), the evidence (fenced, capped, labeled as run by the harness), and the worker's `## What I changed and why` note under that heading, fenced, capped, defanged and labeled model-written. `pr-check` ignores fenced blocks, so pasted text can't stand in for a missing fact line.
7. **Gate** — Pre-spin-down checklist, run in the record job (`scripts/factory-run-finish.sh` + `scripts/factory-run-record.py`, #162) and written to the run record's `gate` and `gate_passed`. It is judged only on runs that opened or updated a PR (`pr_opened`, `pr_updated`); every other outcome records all checks `skip` and `gate_passed: false` (nothing to gate). Six checks run in-job and record real `pass`/`fail`: `spec_present` (the approved spec was read), `cost_recorded` (cost method is not `not_measured`), `budget_cap` (issue spend to date ≤ the cap; `skip` when no cap is known), `run_record_valid` (the record passes `scripts/factory-validate-run.py`), `pr_template` (the PR body has the factory-run markers, the Factory loop and Safety checklist sections, and `Closes`/`Refs #<issue>`), and `no_workflow_changes` (the PR diff touches nothing under `.github/workflows/`); a check whose PR read fails stays `skip`. `pr_check` and `gitleaks` stay `skip`: they are the required PR checks, which a `GITHUB_TOKEN` push can't start in-job (#74), so they are confirmed on the PR head before merge, not here. **Rule:** `gate_passed` is true only when all six in-job checks are `pass` and no check is `fail`; the PR body's `Gate:` line names the passed, failed and skipped checks. Any `fail` turns the record job red (`::error`) after the record is posted and the PR body updated, so the miss is loud but still logged.
8. **PR** — Standard PR contents (template v2 when landed); worker + gate fill human sections; run end fills the factory-run block.
9. **Review** — Grok Bot: one `Factory review` comment (`skills/review-local-pr.md`). Fixes via `/oc fix <what to fix>` on the PR (owner comment; workflow `.github/workflows/opencode-fix.yml`, issue #55): only open same-repo PRs whose head is `oc/issue-<N>-<run_id>`. Job A (`scripts/opencode-build-fix-context.py`, `scripts/opencode-agent-fix.sh`) checks out the PR head and gives the worker the linked issue body + approved spec, the PR file list and the **owner** review and PR comments posted since the last push (capped, as data); the same path policy applies to the fix patch, judged against the PR head. Job B (`scripts/opencode-publish-fix.sh`) pushes one commit to the same branch, refusing if the head moved since job A (`--force-with-lease` on that SHA, never a plain force), and comments the run facts (`Predicted cost: not predicted (fix run)`), the harness verification output on the fixed branch and the worker's labeled note on the PR. Fix runs use the same git-only worker shell and the same harness verification as build runs; the spec file is restored to the exact approved copy. It opens no new PR.

   **Checks on bot PRs (#74).** A PR opened, or a branch pushed, by a publish job uses the workflow `GITHUB_TOKEN`, so GitHub creates the `pull_request` runs for pr-check and gitleaks in an approval-required state (they show as failed runs with no jobs once the PR is closed). Before review, the manager gets them running on the head commit in one of two ways: Michael (or anyone with write access) clicks **Approve workflows to run** on the PR, or Grok Bot runs `bash scripts/factory-kick-checks.sh <PR>` from the owner's gh login, which closes and reopens the PR only when pr-check or gitleaks is missing on the head (refuses anything but an open same-repo `oc/issue-<N>-<run_id>` PR). Then `gh pr checks <PR> --watch`. Don't use `workflow_dispatch` for this: checks from dispatched runs are not evaluated for pull requests or required status checks.
10. **Approval by risk** — **trivial:** Factory Manager after green CI and passing gate. **Normal / high:** Michael (see merge authority below). **Human gate** (product gate / merge): **Recommendation** + **Why** on the PR or in chat; optional `Recommendation:` line on the PR template.
11. **Merge** — Factory Manager within authority; workers never merge. Update branch onto latest default branch; required CI green on head commit; merge commit only.
12. **Logging** — Run record JSON in the PR and a copy on the issue.
13. **Financials** — dbt + dashboard refresh (scheduled workflow); Grok Bot weekly spend report.

**Human gates (recommendation + why)** — at spec approval, product gate / merge, model or routing choice, and scope split, the Factory Manager or planner never hands the owner a bare menu. Always lead with **Recommendation:** one clear option; **Why:** 1–3 concrete bullets (cost, risk, evidence such as CI checks, run cost, or spec match); alternatives get one short line each. Same shape for approval packs and PR ready-for-review summaries. Detail: `skills/factory-manager.md`.

**Protected spend/security scripts** (workers may not edit these; deletes, renames and chmod stay forbidden for every existing script). The list lives in `scripts/opencode-artifact-scan.sh` (`PROTECTED_SCRIPTS`, printed by `--list-protected`) and is mirrored here. Decision 2026-11-10, superseding the 2026-11-02 "existing guardrails locked" rule for *edits only*.

- `scripts/deepinfra-cost.sh`
- `scripts/factory-approve-spec.py`
- `scripts/factory-budget-vars.py`
- `scripts/factory-check-model.py`
- `scripts/factory-classify-failure.py`
- `scripts/factory-cost.sh`
- `scripts/factory-issue-spend.py`
- `scripts/factory-merge.sh`
- `scripts/factory-predict-cost.py`
- `scripts/factory-run-body.sh`
- `scripts/factory-run-end.sh`
- `scripts/factory-run-finish.sh`
- `scripts/factory-run-pack.sh`
- `scripts/factory-run-record.py`
- `scripts/factory-run-start.py`
- `scripts/factory-run-start.sh`
- `scripts/factory-spec-check.py`
- `scripts/factory-status.sh`
- `scripts/factory-trusted-git.sh`
- `scripts/factory-usage.py`
- `scripts/factory-validate-run.py`
- `scripts/harden-repo.sh`
- `scripts/install-gitleaks-ci.sh`
- `scripts/install-hooks.sh`
- `scripts/opencode-agent-fix.sh`
- `scripts/opencode-agent-run.sh`
- `scripts/opencode-agent-stage-patch.sh`
- `scripts/opencode-artifact-scan.sh`
- `scripts/opencode-capture-usage.sh`
- `scripts/opencode-git-push-lease.sh`
- `scripts/opencode-git-push-scoped.sh`
- `scripts/opencode-install.sh`
- `scripts/opencode-publish-fix.sh`
- `scripts/opencode-publish-pr.sh`
- `scripts/opencode-publish-spec.sh`
- `scripts/opencode-run-facts.sh`
- `scripts/opencode-run-jsonl.py`
- `scripts/opencode-run-meter.sh`
- `scripts/opencode-spec-draft.py`
- `scripts/opencode-spec-repair.sh`
- `scripts/opencode-spec-run.sh`
- `scripts/opencode-spec-seed-context.py`
- `scripts/opencode-stage-spec-files.sh`
- `scripts/opencode-usage-report.sh`
- `scripts/opencode-verify.sh`
- `scripts/opencode-verify-repair.sh`
- `scripts/opencode-worker-test.sh`
- `scripts/pr-check.sh`
- `scripts/protect-main.sh`


**Verify (every PR):** CI + evidence on the PR (screenshots required for UI); fill the **Factory loop** section of the PR template so adherence is auditable; never merge on red/skipped required checks. Acceptance numbers must include the metric from the original ask (what the human actually complained about), not only proxies; the post-merge check reports that metric against its baseline. For high-risk changes to model or data output, show real before/after output from a cloud agent before the product gate (capped spend, publishes nothing), using the secrets listed in `DOCS.md`; don't defer the evidence to after merge. Any user-facing output change shows the project's key view (defined in `DOCS.md`, e.g. the top 10 items readers see first) before and after, before approval. A done claim on user-facing work waits for a hand audit of that real key view. If the owner explicitly chooses to verify on the next scheduled run instead (allowed only when the revert trigger can be checked from the run's numbers), record that choice and the revert trigger in the PR body. A revert trigger anyone can check from the run's numbers (e.g. a health number gets worse, a key-view item loses something) fires on its own: revert with a merge commit and tell the owner right after. A done bar or revert trigger must be rerunnable: the run log prints the number, the baseline has a written definition of how it is measured next to it, and the script or query that computes it is committed to the repo; a baseline no one can rerun can't be a done bar or revert trigger. Before a metric becomes a done bar, test it against the cases the human flagged by hand (they are must-pass tests) and hand-check a sample of unflagged and extra-flagged items for misses and false alarms; a noisy metric becomes a hand-check flag list, not an auto-revert trigger. A trigger that needs judgment (e.g. deciding an output is wrong, or unclear cause) waits for the owner's word. A performance or cost feature (e.g. a cache) doesn't count as shipped until a real run shows it working (e.g. logged cache hits on a second run over the same input). Merges that touch only docs or `.factory/` files skip expensive data-regeneration jobs; merges that change the code producing user-facing output still run them in full.

**Product gate (human)** — required for **normal** and **high** work; skipped only for **trivial**. When approval arrives in chat (or elsewhere), the manager **edits the PR description first** (step 7 checked + Human reviewed before merge: yes + who), then merges — chat alone is not the audit trail. A human approver's approval that names the PR (e.g. "approve #88"), posted by them in the project's factory room or in a 1:1 chat with the manager, **is a direct merge instruction for that PR**: the manager merges it itself, with no second confirmation in another chat, once the PR body is updated, the branch is 0 behind the default branch, and required checks are green on the head commit. It covers only the named PR; a relay from another bot is not approval. A blanket approval ("approve all open PRs") covers only PRs that were review-ready with evidence posted at that moment; it doesn't cover drafts, later revisions, or open product choices inside a PR (thresholds, options), which still need the human's explicit pick. A human may explicitly pre-approve a named PR before it's finished ("I preemptively approve #N, no need to check back"); then it merges once agent review and CI pass, the PR body records the pre-approval and its conditions, and anything beyond the agreed scope still comes back.

**Ship → monitor deploy → feed back** — merge only when authority allows; watch post-merge deploy CI; fix if red; lessons → rules/skills or new issues.

## Merge authority (by design)

| Risk class | Examples | Who may merge |
|---|---|---|
| **trivial** | Typos, docs-only, comment-only, pure playbook sync with **no** product/behavior change | Factory manager **may** merge after green required CI (no human wait) |
| **normal** | Features, bugfixes, behavior changes, **any UI / frontend / website / pages** | **Human product gate first** — do **not** auto-merge |
| **high** | License, secrets, auth, crypto, safety claims, workflows, CODEOWNERS, supply chain | **Human required** before merge |

If unsure whether something is trivial vs normal, treat it as **normal** and wait for a human.

## UI / frontend evidence

Any PR that changes a website, page, or UI **must** put screenshots in the PR **Evidence** section (embed or link; before/after when practical, or current state + what changed). Thread-only comments do **not** count. No Evidence screenshots → incomplete; do not ask for merge.

## Post-merge deploy

After merge: watch the repo’s deploy / pages / CD workflows on the default branch. If deploy CI fails, open a fix PR (or continue on the same issue) promptly — do not walk away after a green PR CI. Comment deploy status on the issue.

## Scheduled jobs (cron) watch

Scheduled workflows (daily data jobs, nightly builds) can fail with no PR in flight. At the start of each work session, and after any merge that touches a scheduled job, check the latest scheduled runs on the default branch. If one failed, open (or reopen) a bug issue with the failing step and log excerpt, tell the human, and treat it as top priority. Also note run duration trends; a big jump is worth an issue. A green run is not enough: confirm the job's output actually reached its destination (for example, the published site shows today's data). Pushes made with the default workflow token do not trigger other workflows, so a job that commits data can silently skip the deploy. Also check that scheduled runs actually start: GitHub delays or drops scheduled runs under load, worst at the top of the hour, so schedule cron jobs at an odd minute (for example `17 6 * * *`, not `0 6 * * *`) and schedule early enough that a delay of several hours is harmless. Keep scheduling inside GitHub Actions (no outside scheduler). For a daily job that matters, schedule several guarded crons spread over a few hours (each exits immediately if today's run already succeeded, all in one concurrency group, and no-op runs must not redeploy or publish), because GitHub can create scheduled runs many hours late. Also note GitHub disables schedules on public repos after 60 days without repository activity; confirm the project's activity keeps them alive. Flag a finding only when no run has *finished* by the project's freshness deadline (e.g. late morning), not merely when a start is late. A routine or scheduled check that hasn't posted its result by its deadline counts as a failure: the manager or worker says so in the project room right away instead of going quiet. If a job has a time or cost limit that degrades quietly when hit (skips work instead of failing), the daily check flags any run above about 80% of that limit (judge headroom by the worst of the last ~7 runs, not one run, since run time can swing 2x day to day), and any PR that adds work to that job must show a projection of the whole job, with every step scaled to the expected growth, under the limit before merge. A scheduled run that skips because the job already succeeded that day (UTC) is not a failure. The daily check reports the project's headline health numbers listed in `DOCS.md` (e.g. items published, items hidden or dropped, items shown correctly).

## Folder map

```
.factory/
  FACTORY.md                      ← this playbook (keep thin)
  DECISIONS.md                    ← append-only project decisions for this repo (giver drafts, manager commits). Separate from the template's DECISIONS.md, which logs method changes.
  DOCS.md                         ← map to repo docs (pointers only, no copies)
  MODEL_ROUTING.md                ← which model per task; what to do when spend limits hit
  skills/
    factory-loop.md               ← run the loop on an issue
    factory-manager.md            ← Factory Manager: specs, gates, routines, recommendation-first owner asks
    intake-from-coordinator.md    ← coordinator: chat → issue → hand off to manager
    giver.md                      ← giver: asks ledger, decision drafts, healthy challenge
    liability-gates.md            ← hard stops (secrets, license, CI, over-claims, merge authority)
    local-open-weights-run.md     ← local agents only: run an issue on a Local open-weights model with your own provider key
    local-owner-setup.md          ← owner, once per computer: gh, hooks, DeepInfra key, antivirus, allowlist
    local-agent-safety.md         ← owner, once: secret-scan hook, scoped gh token, command approvals, protect main
    review-local-pr.md            ← reviewing bot: Factory review comment on a local agent's PR
  sketches/                       ← copy these into the repo root / .github/
    CONTRIBUTING.md
    github/pull_request_template.md
    github/CODEOWNERS.example
    (add repo-specific skills under skills/, not sketches/)
```

- **Factory skills** → `.factory/skills/`
- **Local agent rule** → `.cursor/rules/factory.mdc` (always on in Cursor; `do issue N`, `address the review on PR N`)
- **Repo documentation** → stays in the repo (`README`, `docs/`, …); list paths in `DOCS.md`
- **Contributor / PR / owners sketches** → copy from `.factory/sketches/` into the repo, then point `DOCS.md` at them

## Rules

- Pin a model on every agent launch per `MODEL_ROUTING.md`; cheapest capable model first; never enable on-demand spend yourself

- Humans own “is this useful?” for all **normal** and **high** work; only **trivial** may auto-merge
- Chat (or issue) product-gate approval must be **written onto the PR description** before merge
- **Update the branch right before every merge** (trivial, or after the human gate): if behind the default branch, update it, wait for required CI green on the new head, then merge — never a behind branch or stale-commit CI. Clean catch-up keeps approval; conflicts or changes to the PR’s own diff/behavior → re-verify and tell the human (re-ask the gate for normal/high). Update before human review, too. Before you report a PR as behind or conflicting, check it is not already merged.
- **Bypass merges:** If you merge with an admin/ruleset bypass, the bypass skips every rule including the up-to-date check, so first verify by hand that the branch is 0 commits behind the default branch and that all required checks are green on the current head SHA, then merge with a merge commit.
- **Merge commits.** Merge with a merge commit. Do not squash-merge or rebase-merge; keep those methods disabled in repo settings.
- History in GitHub + this folder — not only chat
- Leave work pick-uppable from issue/PR alone
- Agents see their own CI/evidence (incl. UI screenshots) before asking for review
- Follow `skills/liability-gates.md` on every change
- After merge, monitor deploy CI and correct failures
- Check scheduled (cron) workflow runs each session; a failure becomes a top-priority bug issue
- Drop process that stopped helping
- **Agent cap:** run at most 4 coding agents at once (a repo may set its own number in DECISIONS). Keep a restart list on each issue (what's running, its branch, the next step) so a pause or usage limit loses nothing
- **Outside coding agents** (outside the default harness) run this same loop and gates. Their cost needs its own explicit yes from the owner (this rule is not that yes); once approved, record the route in DECISIONS and `MODEL_ROUTING.md` before first use
- **Default worker path:** selected issues run on **GitHub Actions + DeepInfra** via `/oc run` (see `.factory/VISION.md`). Only `factory:selected` issues get a spec or that run.
- **Local open-weights harness (optional fallback):** when Actions can't run, the human works from the approved spec in local Cursor with the Local open-weights model from `MODEL_ROUTING.md` (`skills/local-open-weights-run.md`). Same loop and gates; the API key is never committed; each issue aims for under $0.10 of provider spend with a hard cap of $1 (complex may scale up; split anything bigger)
- **Local agent safety:** a local agent runs only after the owner has done the one-time setup in `skills/local-agent-safety.md` (gitleaks pre-commit hook, scoped `gh` token, command approvals on)
- **Local-agent PRs:** pass the PR check (`scripts/pr-check.sh`) and get a `Factory review` comment from the reviewing bot (`skills/review-local-pr.md`) before the human merge gate
- **Questions to the owner** are one decision each: **Recommendation** first, **Why** (1–3 bullets), then (a)/(b) alternatives in one short line each — so a short reply can't be read two ways (see Human gates above; `skills/factory-manager.md`)

## Private repos

The loop and gates are the same; a few settings and costs differ. Check GitHub's current plan docs when setting up, since limits change.
- **Plan:** branch protection, rulesets, and GitHub Pages on a private repo need a paid plan (Pro, Team, or higher). Without them, merge gates are enforced by the manager alone, so record that in DECISIONS and keep the bypass-merge checks by hand.
- **Actions minutes are capped** on private repos (included minutes per month, then billed or blocked). Count CI and scheduled jobs against that budget: add the monthly minutes used to the daily check, flag at about 80% of the allowance, and avoid redundant runs (path filters, concurrency groups, one guarded backup cron instead of many).
- **Access is explicit:** every bot, cloud agent, and GitHub app needs to be granted the repo. Check this first when an agent can't see the repo, issues, or CI.
- **What relaxes:** no outside issues or PRs, and no 60-day schedule shutoff (that only applies to public repos). Liability gates about public claims, license notices, and contributor terms matter less while the repo stays private, but secrets, CI, risk-class, and merge gates stay in full. Before making a private repo public, run the full `skills/liability-gates.md` review first (secrets in history, licenses, claims).

## Daily newcomer review (optional, recommended for live products)

Once a day, after the scheduled job finishes, the manager launches a short cloud-agent review (pinned to the trivial/normal model, a few minutes' cap) that looks at the live product as a newcomer would, against `DOCS.md` and the project goals. It logs only obvious problems (misaligned with goals, unhelpful, clearly bad data or output) as issues: at most ~3 per day, de-duplicated against open issues, each with evidence (screenshot or live data) and the goal it misses, plus the review's run ID. Fixes go through the normal loop and risk gates; only true trivial fixes auto-merge.


## Evidence rules (from live misses)

- **Close on proof, not on merge.** A fix for a production failure closes its issue only when a real production run's log shows the fix actually executed. A merged PR or a passing unit test is not enough.
- **"Closes" only for the issue a PR finishes.** Ledgers, trackers, and parent issues that stay open get "Refs #N" in the PR, never Closes/Fixes/Resolves, because GitHub auto-closes them on merge. Agent review flags a closing keyword that points at a standing issue.
- **Test the real sequence.** Tests for guards, gates, and workflow steps must reproduce the real order and environment (branch switches, checkouts, secrets), and must show a deliberately broken case being blocked, not only a healthy case passing. Say in the PR whether evidence came from a real Actions run or a reproduction.
- **Benchmarks can't grade themselves.** A benchmark labeled by a model must use a different model (ideally a different family) than the one the change uses, with agreement reported; a human spot-check is a bonus. The same goes for reference lists: fix them before the code changes, independent of the code being measured.
- **Stochastic outputs need a stability check.** When a change relies on sampling or model judgment, run the same input several times with different seeds before merge and report how many results flip; fix the seed for production only after that. Any extra model gate that can veto the human's rule (e.g. a "coherence" check on top of a threshold) is a product choice: surface it, and count its blocks as failures rather than quiet defaults.
- **"Approve whatever you recommend"** is a valid approval only for a recommendation already stated in the room for that PR, with its option named in the PR body ("approved as recommended: keep the check").
- **Standing approval ("you have my approval, use your judgment")** is logged in DECISIONS with its date, scope, and how to revoke it. Under it the manager still posts evidence before each normal/high merge, and still brings back: liability-gate items (workflow/CI permissions, secrets, licensing, public claims), anything that raises steady-state cost past the owner's target, and new reader-facing behavior. It lapses if the owner narrows or revokes it.
- **Count every quiet drop.** Any step that silently drops, skips, or filters output a reader would see (planets, items, rows) must report a count in the run summary and the daily check, and name large ones. A drop that's only visible in raw logs is a hidden failure.
- **The manager may decline a check.** When a challenge (from the giver or a reviewer) costs more than it's worth, the manager says so with a reason instead of absorbing every check; the owner can overrule. Agreeing by default turns every catch into scope.
- **Owner updates.** The manager keeps posting status on ongoing work in the room, and posts one short end-of-day summary there (at a fixed time): decisions needed from the owner, what shipped, open risks. The debate stays in the room for when the owner wants it.
- **DECISIONS authorship.** Commits may show the owner's account or a bot account, because commits go through those accounts; the giver drafts and the manager commits.
- **Evidence tied to code.** Screenshots and verification evidence are saved under a path keyed to the commit they show (e.g. `docs/evidence/pr-N/head-<sha>/`). Retake them only when a catch-up touches front-end files or changes the PR's own diff.
- **No hidden faults.** A change to a report, monitor, or check may not mute a recurring fault unless that fault has its own linked root-cause issue; the report keeps showing it (e.g. how many days in a row).
- **Date-proof tests.** Tests never pair a hardcoded date with the real clock: freeze or inject the clock, and test expiry and edge dates on purpose with a case just past the limit. When one such test turns up, sweep for others.
- **Fresh-sample proof.** A quality or guard fix keeps its regression fixtures, but isn't done until it's scored (raw N of M) on fresh data it wasn't built from.
- **Paid tests check their inputs first and stop hard.** Before a paid test spends, confirm its preconditions can be met (e.g. the input volume actually exists); if not, stop and report rather than top up. A cost cap must abort the run, not just log, and is proven by a deliberately over-cap case before it guards real spend. An overrun is reported as a finding with the actual amount.
