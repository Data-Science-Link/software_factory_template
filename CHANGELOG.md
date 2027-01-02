# Changelog

All notable changes to this template are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- **Model routing simplified to default + `model:strong` fallback** ([#412](https://github.com/Data-Science-Link/software_factory_template/issues/412), part of [#391](https://github.com/Data-Science-Link/software_factory_template/issues/391)): `.factory/models.yaml` now declares `default_model` (`deepseek-ai/DeepSeek-V4-Flash-0731`) and `fallback_model` (`Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo`). `scripts/factory-route-model.py` replaces `factory-predict-cost.py`; run start refuses only when recorded prior spend is at or over the $1 cap (no preflight prediction). Adopter `complexity:*` / `work_type:*` labels still classify specs but do not change routing; legacy `routing_rules:` starters keep working. CLI: `route-model` (was `predict-cost`). `pr-check.sh` treats `Predicted cost:` as optional on factory-run PRs.

### Added

- **One automatic harness Verification repair for `/oc` build and fix runs** ([#363](https://github.com/Data-Science-Link/software_factory_template/issues/363)): when Verification fails after the worker, the harness runs one more OpenCode session (`factory-build` or `factory-fix`) with the failure excerpt, rebuilds the patch, and re-runs Verification. Repair is skipped when job time or issue/run cost caps would be exceeded; repair uses half the agent step cap. The repair prompt forbids weakening pre-existing tests; `scripts/verify-repair-test-guard.py` enforces a simple content heuristic. After repair, publish requires `Result: PASS`; cost and tokens count in metering; `verify_repair_attempts` is recorded on `run-start.json` (artifact + record dir) and the run record; scorecard `zero_retries` / `pass_at_1` treat a repair as a retry. Failures are classified as `verification_failed` and summarized on the issue.
- **DeepSeek V4 Flash `reasoningEffort: medium`** on the pinned OpenCode v1.19.5 config (`opencode.json` model `options.reasoningEffort`, forwarded by `@ai-sdk/openai-compatible` to DeepInfra `reasoning_effort`). Intended to reduce billed reasoning-as-output tokens; measure on the next pilot.
- **Deterministic spec and PR gates, staged warn-then-fail** ([#364](https://github.com/Data-Science-Link/software_factory_template/issues/364), part of [#38](https://github.com/Data-Science-Link/software_factory_template/issues/38)): `/oc spec` now hard-fails a draft that misses required non-empty sections, lists a non-concrete Files path, has unparseable Verification shell, uses bare `rg`/`grep` to assert absence, or names a Verification file that is not in the repo or the Files list (`scripts/factory-spec-check.py`, reused by `scripts/opencode-spec-draft.py`). One automatic repair re-prompt runs with the exact lint errors; a second failure posts the usual no-draft note. `scripts/pr-check.sh` compares PR files to the spec Files list (always allowing `factory/specs/issue-N.md`) and warns by default; set `FACTORY_FILE_SCOPE_MODE=fail` or `.factory/file-scope.yml` `mode: fail` to fail later. The warning is also written to the run record `notes`.
- **Good `/oc` run quality scorecard** ([#363](https://github.com/Data-Science-Link/software_factory_template/issues/363)): [`scripts/opencode-run-quality.py`](scripts/opencode-run-quality.py) scores sanitized session exports from `$OC_RECORD_DIR/usage` and run records against pass@1, cost ≤ $0.15 and ≤ 2× predicted, `tokens_out` ≤ 4,000, cache hit ≥ 50%, no loops, agent job ≤ 120s spec / ≤ 240s build, and a surgical spec `## Files` diff. Spec/build/fix harness scripts write `run-quality.md` after metering and never fail the worker on a score. See [`docs/RUN_QUALITY.md`](docs/RUN_QUALITY.md).

### Fixed

- **`surgical_diff` false failure on harness-staged specs** ([#363](https://github.com/Data-Science-Link/software_factory_template/issues/363)): `scripts/opencode-run-quality.py` now uses `scripts/factory-file-scope.py` allowance logic so `factory/specs/issue-N.md` in a patch does not fail the scorecard.
- **Spec lint gap for CI absolute paths in Verification** ([#364](https://github.com/Data-Science-Link/software_factory_template/issues/364)): `scripts/factory-spec-check.py` rejects `cd` to absolute paths and `/home/runner` / `$GITHUB_WORKSPACE` paths; `scripts/opencode-prompt.sh` states that Verification runs from the repo root with relative paths only.
- **Spec worker README and Cost forecast prose** ([#364](https://github.com/Data-Science-Link/software_factory_template/issues/364)): mention `factory/specs/README.md` only when present under `FACTORY_TEMPLATE_DIR`; `scripts/opencode-spec-draft.py` fills `## Cost forecast` from the same predicted token/cost numbers as front matter.
- **`pr-check.sh` Broken pipe under pipefail**: issue-number extraction uses `sed -n '1p'` instead of `sed | head`.
- **Run quality `within_job_time`**: prefers `agent_wall_s` from `run-clock.json` when the agent job records it.
- **`approve-oc-runs` startup failures and bot PR holds** ([#74](https://github.com/Data-Science-Link/software_factory_template/issues/74), [#214](https://github.com/Data-Science-Link/software_factory_template/issues/214)): GitHub blocks `pull_request_target` by default on public repos (2026-12-02). The workflow now listens for `workflow_run` **completed** on owner-started `/oc` jobs (`opencode-spike` / `opencode-fix` in this repo; `opencode-run` / `opencode-fix` in product callers), plus `workflow_dispatch`. It sweeps held `pr-check` / `secret-scan` runs for same-repo `oc/` branches only. Product adopters get `reusable-approve-oc-runs.yml` and `callers/approve-oc-runs.yml`.
- **Harness verification reinstalled adopter Python deps on every `/oc` build** ([#372](https://github.com/Data-Science-Link/software_factory_template/issues/372); perspectiverse runs 52378036611 and 52546689751 spent ~127–132s in `pip install` vs ~7s of actual verification): `scripts/opencode-verify.sh` prefers `uv` for the scratch venv and installs, with `UV_CACHE_DIR` / `PIP_CACHE_DIR` under `/tmp` (sandbox-readable, never the adopter git tree). Reusable run/fix workflows install `astral-sh/setup-uv` with cache enabled and restore a pip fallback cache keyed on the adopter `requirements*.txt` / `pyproject.toml` / lockfiles. Missing uv or a cache miss falls back to a normal install. Agent jobs set `cache-mode: write` because `issue_comment` cache tokens are otherwise read-only.
- **`factory-build` / `factory-fix` custom `prompt` replaced OpenCode `default.txt`** ([#363](https://github.com/Data-Science-Link/software_factory_template/issues/363); live `DeepSeek-V4-Flash-0731` loops on `perspectiverse` [#341](https://github.com/Data-Science-Link/perspectiverse/issues/341), runs 52370210044 and 52377406687): OpenCode v1.19.5 uses `input.agent.prompt ? [input.agent.prompt] : SystemPrompt.provider(...)`, so a short role prompt wiped the built-in tool-use and concision instructions. `opencode.json` now omits `prompt` on `factory-build` and `factory-fix` (keeping `steps`, `temperature: 0.6`, `limit.output: 8192`, `compaction.prune`, and `--agent factory-<role>`). Role rules stay in the user-message prefix. `factory-spec` keeps its short read-only prompt.
- **Repetition-loop runs classified as `error_class=other`**: `scripts/factory-classify-failure.py` reads sanitized `usage/session-*.json` (`--session-dir`, else `$OC_RECORD_DIR/usage`, else `usage/` next to `--log`) and returns `repetition_loop` on `finish=length` / `tokens.output >= 8000` with no `edit`/`write`/`apply_patch` tool parts. `scripts/opencode-agent-run.sh` and `scripts/opencode-agent-fix.sh` use the same session signal and accept `K`-suffixed `usage-metrics.md` output counts (`8.4K`, `32.2K`).
- **Adopter `/oc` record job looked for `scripts/factory-validate-run.py` in the product repo** (live `v0.1.15` test on `perspectiverse` [#341](https://github.com/Data-Science-Link/perspectiverse/issues/341), run 52375049987): `scripts/factory-run-record.py` loads the validator from its own directory or `$FACTORY_TEMPLATE_DIR/scripts`. Sibling template scripts used by site build and run-pack resolve from the script directory; adopter `factory/runs` and models overrides still come from the working tree.
- **Harness verification used system Python without adopter test dependencies** (same live run): `scripts/opencode-verify.sh` keeps the job `PATH` / `pythonLocation` from `setup-python`, creates an isolated venv in the scratch copy (never `.venv` in the adopter tree), installs adopter requirements / pyproject extras, and adds `pytest` when the Verification block invokes it.

- **Adopter `/oc` overlay overwrote and deleted tracked product files** (live `v0.1.14` test on `perspectiverse` [#341](https://github.com/Data-Science-Link/perspectiverse/issues/341), run 52370210044): `scripts/factory-template-overlay.sh install` no longer copies template `.factory/*`, `scripts/`, or `opencode.json` into the adopter work tree and never runs `rm -rf scripts`. Reusable run/spec/fix workflows invoke factory scripts from `$FACTORY_TEMPLATE_DIR/scripts/...`, load OpenCode config via `OPENCODE_CONFIG`, and resolve models/schemas from the template checkout without mutating adopter git state.
- **`factory-build` `temperature: 0.1` repetition loop** (same live run): role agents now use DeepSeek's recommended `temperature: 0.6`, and each DeepInfra model sets `limit.output: 8192` (OpenCode v1.19.5 schema; `limit.context` is required alongside `output`). A stuck turn that finishes with `finish=length` / high output tokens and zero file edits is classified as `error_class=repetition_loop` instead of `other`.

- **Reusable `/oc` workflows failed at startup on `${{ runner.temp }}` in job-level `env:`** (live `v0.1.13` test on `perspectiverse` [#341](https://github.com/Data-Science-Link/perspectiverse/issues/341)): GitHub Actions does not allow the `runner` context in job-level or workflow-level `env:`. The four `FACTORY_TEMPLATE_DIR: ${{ runner.temp }}/factory-template` lines are removed; `scripts/factory-template-overlay.sh relocate` still writes `FACTORY_TEMPLATE_DIR` to `$GITHUB_ENV`, and the overlay helper already falls back to `$RUNNER_TEMP/factory-template`.
- **Outer markdown fence around a valid `/oc spec` block** ([#360](https://github.com/Data-Science-Link/software_factory_template/issues/360)): `scripts/opencode-spec-draft.py` strips one outer ` ```markdown ` / ` ```md ` / ` ```yaml ` / bare ` ``` ` fence between the factory-spec markers before validation. Monologue-only output with missing markers still fails closed.

### Changed

- **OpenCode role agents for pinned v1.19.5** ([#363](https://github.com/Data-Science-Link/software_factory_template/issues/363)): `opencode.json` defines `factory-spec`, `factory-build`, and `factory-fix` with bounded `steps` and `temperature: 0.6`. Spec/build/fix harness scripts call `opencode run --agent factory-<role>`. `compaction.prune` is enabled. Build and fix prompts no longer tell the worker to read all of `.factory/FACTORY.md`; the approved spec `## Files` paths are injected as an explicit read list. `factory-build` and `factory-fix` omit a custom `prompt` so OpenCode keeps `default.txt`; `factory-spec` keeps its short read-only prompt.

- **Adopter-repo `/oc` overlay excluded from `changes.patch`** ([#361](https://github.com/Data-Science-Link/software_factory_template/issues/361), seen on `perspectiverse` [#341](https://github.com/Data-Science-Link/perspectiverse/issues/341)): reusable run/fix/spec workflows move the pinned `factory-template` checkout to `$RUNNER_TEMP/factory-template`, record template files copied into the product workspace that were not already tracked, and unstage those paths before the harness builds `changes.patch` or publish commits. Worker-created files (including a new `scripts/` file) and template-repo runs where those trees are tracked are unchanged.
- **`reusable-factory-site` in product repos without `.factory/schemas/`** (seen on `perspectiverse` factory-site run `52236461125`): the reusable workflow now stages the template run-record schema into the build workspace, copies `factory/budget.yml` when the product repo has none, and `scripts/factory-validate-run.py` plus the Architecture page resolve `.factory/schemas/run-record.schema.json` from `FACTORY_TEMPLATE_DIR` / `factory-template/` when the product root has no schema. Template-repo and adopter builds that already ship the schema are unchanged.

### Changed

- **Factory site** ([#355](https://github.com/Data-Science-Link/software_factory_template/issues/355)): each dashboard page opens with a quick-takeaway banner and a "Why this vs. alternatives" comparison so a VC or developer can scan the thesis, the proof figures, and the trade-offs before the charts and tables.
- **dbt** ([#351](https://github.com/Data-Science-Link/software_factory_template/issues/351)): collapsed reporting models to four logical marts — [`fct_agent_runs`](factory/dbt/models/marts/fct_agent_runs.sql), [`mart_period_spend`](factory/dbt/models/marts/mart_period_spend.sql), [`mart_work_spend`](factory/dbt/models/marts/mart_work_spend.sql), [`mart_model_spend`](factory/dbt/models/marts/mart_model_spend.sql). Site export fans these out to the per-section JSON the Financials tab already reads.

## [0.1.8]

### Fixed

- **Product-repo `/oc` publish jobs** ([#156](https://github.com/Data-Science-Link/software_factory_template/issues/156), seen on `perspectiverse` [#337](https://github.com/Data-Science-Link/perspectiverse/issues/337)): `opencode-publish-spec.sh`, `opencode-publish-pr.sh`, and `opencode-publish-fix.sh` (and fix agent base-script listing) now read pristine factory scripts from the pinned `factory-template` checkout HEAD via [`scripts/factory-trusted-git.sh`](scripts/factory-trusted-git.sh), instead of `git show HEAD:` on the product repo where staged scripts are not tracked. Template-repo self-runs are unchanged.
- [`reusable-opencode-spec.yml`](.github/workflows/reusable-opencode-spec.yml), [`reusable-opencode-run.yml`](.github/workflows/reusable-opencode-run.yml), [`reusable-opencode-fix.yml`](.github/workflows/reusable-opencode-fix.yml): publish (and fix agent) jobs set `FACTORY_TEMPLATE_DIR` and use it when installing tooling from the template checkout.

### Changed

- Caller templates pin `@v0.1.8` / `factory_ref: v0.1.8`.
- [`scripts/factory-init-repo.py`](scripts/factory-init-repo.py): default `--tag` is `v0.1.8`.

### Adopter action

Bump caller `uses:` / `factory_ref:` to `v0.1.8` (or re-run `factory-init-repo.py` / merge from `docs/reusable-workflows/callers/` after the owner tags **v0.1.8**).

## [0.1.7]

### Fixed

- **`reusable-pr-check` in product repos with their own `tests/` tree** ([`reusable-pr-check.yml`](.github/workflows/reusable-pr-check.yml)): template fixture self-tests (`test-predict-cost.sh`, `test-pr-check.sh`, `test-run-records.sh`, and related suites) now run only when the matching template fixture directory exists (for example `tests/predict/`, `tests/run-records/`). Fixes `grep: tests/predict/...` / `FileNotFoundError` failures when a product repo tracks `tests/` without factory fixture subtrees (seen on `perspectiverse` PR #336).
- [`scripts/factory-run-template-selftest.sh`](scripts/factory-run-template-selftest.sh): shared guard used by the reusable workflow install workspace.

### Changed

- Caller templates pin `@v0.1.7` / `factory_ref: v0.1.7`.
- [`scripts/factory-init-repo.py`](scripts/factory-init-repo.py): default `--tag` is `v0.1.7`.

### Adopter action

Bump caller `uses:` / `factory_ref:` to `v0.1.7` (or re-run `factory-init-repo.py` / merge from `docs/reusable-workflows/callers/` after the owner tags **v0.1.7**).

## [0.1.6]

### Added

- **Automatic combined GitHub Pages deploy** ([`reusable-factory-site.yml`](docs/reusable-workflows/reusable-factory-site.yml)): `deploy_mode` input (`auto` | `standalone` | `artifact-only`, default `auto`) detects other workflows that use `actions/deploy-pages` and, when found, uploads `factory-site-bundle` instead of calling `deploy-pages`. Standalone mode unchanged for factory-only sites.
- [`scripts/factory-site-deploy-mode.sh`](scripts/factory-site-deploy-mode.sh): offline-testable deploy mode resolution (also used in CI).
- [`scripts/factory-merge-pages-bundle.sh`](scripts/factory-merge-pages-bundle.sh) and [`snippets/pages-merge-factory-bundle.yml`](docs/reusable-workflows/snippets/pages-merge-factory-bundle.yml): product `pages.yml` integration to mount the dashboard under `/factory/`.
- **Optional subpath builds**: `FACTORY_SITE_BASE_PATH` / `--base-path` on `factory-site-build.sh` and `factory-site.py` can emit a `<base href>` when explicitly set; default builds use relative links only (no `<base>`), so artifact bundles work under `/<repo>/factory/` on GitHub Project Pages.

### Changed

- v0.1.5 `deploy_pages` remains on the reusable workflow; when `deploy_mode` is `auto`, `deploy_pages: false` still forces artifact-only.
- Caller templates pin `@v0.1.6` / `factory_ref: v0.1.6`.
- [`scripts/factory-reusable-check.py`](scripts/factory-reusable-check.py): contract checks for `deploy_mode`, `factory-site-bundle`, and `factory-site-deploy-mode.sh` on `reusable-factory-site.yml`.

### Adopter action

Bump caller `uses:` / `factory_ref:` to `v0.1.6`. Product repos with an existing Pages workflow: add the snippet from `docs/reusable-workflows/snippets/pages-merge-factory-bundle.yml` to `pages.yml` (or set `deploy_mode: standalone` only when the factory dashboard should replace the product site). Remove manual `deploy_pages: false` when `auto` detection is enough.

**Template-repo owner:** paste [`owner-paste/v0.1.6/reusable-factory-site.yml`](docs/reusable-workflows/owner-paste/v0.1.6/reusable-factory-site.yml) into `.github/workflows/reusable-factory-site.yml` **before** tagging `v0.1.6` (required — product callers invoke the workflow at the tag).

## [0.1.5]

### Fixed

- **Duplicate workflow concurrency** ([`docs/reusable-workflows/callers/factory-site.yml`](docs/reusable-workflows/callers/factory-site.yml)): removed top-level `concurrency:` from the `factory-site` caller template. The paired [`reusable-factory-site.yml`](docs/reusable-workflows/reusable-factory-site.yml) already declares the same group; matching groups on caller and called workflows deadlock and cancel the run with zero jobs (seen after pinning v0.1.4).

### Added

- **`deploy_pages` on `reusable-factory-site`** ([`docs/reusable-workflows/reusable-factory-site.yml`](docs/reusable-workflows/reusable-factory-site.yml)): optional `workflow_call` input (default `true`). When `false`, public repos skip the Pages deploy job and the build job uploads the `factory-site` artifact only, so an existing product `pages.yml` is not overwritten.

### Changed

- [`scripts/factory-reusable-check.py`](scripts/factory-reusable-check.py): fails when a caller declares top-level `concurrency:` while its paired reusable workflow also declares top-level `concurrency:`.
- [`scripts/factory-init-repo.py`](scripts/factory-init-repo.py): strips top-level `concurrency:` from generated `factory-site.yml` caller stubs.

### Adopter action

Remove the `concurrency:` block from your product-repo `.github/workflows/factory-site.yml` caller (if you copied it from v0.1.4), bump `uses:` / `factory_ref:` pins to `v0.1.5`, or re-paste from `docs/reusable-workflows/callers/` after the owner cuts the tag. If your public repo already publishes its product site to GitHub Pages, uncomment `deploy_pages: false` on the `factory-site` caller. Template-repo owners must paste [`owner-paste/v0.1.5/reusable-factory-site.yml`](docs/reusable-workflows/owner-paste/v0.1.5/reusable-factory-site.yml) into `.github/workflows/reusable-factory-site.yml` before tagging **v0.1.5** so callers receive the `deploy_pages` input at the pinned ref.

## [0.1.4]

### Fixed

- **Caller workflow permissions** ([`docs/reusable-workflows/callers/`](docs/reusable-workflows/callers/)): thin product-repo callers now declare the least-privilege job-level `permissions:` needed by their paired reusable workflow (top-level stays `permissions: {}`). Fixes reusable workflow startup failures when the org default token is read-only (for example `factory-site` needing `pages: write` and `id-token: write`).
- [`scripts/pr-check.sh`](scripts/pr-check.sh) (PR #342): Dependabot PRs (`dependabot[bot]` / `app/dependabot`) skip the `Closes`/`Refs #N` and agent `AI disclosure:` rules; cost, factory-run, and verification rules still apply.

### Changed

- [`scripts/factory-reusable-check.py`](scripts/factory-reusable-check.py): fails when a caller job grants fewer (or extra) permissions than the union required by its reusable workflow's jobs; callers must keep top-level `permissions: {}`.
- Caller paste templates pin `@v0.1.4` with matching `factory_ref: v0.1.4`.

### Adopter action

Re-paste or merge updated caller YAML from `docs/reusable-workflows/callers/` (all five files) and align `uses:` / `factory_ref:` to `v0.1.4`, or run `factory-sync-repos.py` after the owner cuts the tag.

## [0.1.3] - 2026-12-12

### Fixed

- [`reusable-pr-check.yml`](.github/workflows/reusable-pr-check.yml): factory self-tests now always use the pinned template's full `.factory/models.yaml`. This fixes `KeyError: 'token_priors'` in `Cost prediction tests` and the `Spec template vs models.yaml drift` failure on product repos that ship the short starter `models.yaml` (first seen on `the_depositum` PR #53).
- [`reusable-pr-check.yml`](.github/workflows/reusable-pr-check.yml): on product repos, the `Doc links and script refs` gate now audits the pinned template checkout (`factory-template`) instead of the product repo's own docs. The template repo itself keeps checking its own PR docs.
- [`reusable-opencode-run.yml`](.github/workflows/reusable-opencode-run.yml), [`reusable-opencode-spec.yml`](.github/workflows/reusable-opencode-spec.yml), [`reusable-opencode-fix.yml`](.github/workflows/reusable-opencode-fix.yml), and [`reusable-factory-site.yml`](.github/workflows/reusable-factory-site.yml): fall back to the template's `.factory/models.yaml` when a product repo only has the short starter without `routing_rules:`, while still keeping a full product-repo override. This prevents `/oc` `router_failed` errors on product repos.

### Changed

- Synced `docs/reusable-workflows/` reference drafts to match the live reusable workflows, keeping the `{{TEMPLATE_REPO}}` placeholder.

## [0.1.2] - 2026-12-11

### Added

- **Full reusable workflow suite now live in `.github/workflows/`** (#156 / PR #338): `reusable-opencode-run.yml`, `reusable-opencode-spec.yml`, `reusable-opencode-fix.yml`, and `reusable-pr-check.yml` join `reusable-factory-site.yml`, so product repos can pin the entire software factory at a semver tag.

### Fixed

- Removed 11 redundant root checkouts from the reusable workflow drafts that previously wiped installed template tooling in product repos.
- Synced pinned Python 3.12 + PyYAML (`requirements-factory.txt`), `.factory/schemas`, and 5 of 6 `pr-check` quality gates into the reusable workflows. `Pre-public hygiene` is omitted so private product repos without `SECURITY.md` do not fail.

### Changed

- Synced `docs/reusable-workflows/` reference drafts to match the live reusable workflows, keeping the `{{TEMPLATE_REPO}}` placeholder.

## [0.1.1] - 2026-12-11

### Added

- **Redesigned factory site as a three-tab companion dashboard** (epic #323):
  - Repo-name inheritance and a modular renderer: the site shell takes the hosting repo's name, and renderers moved into the `scripts/factory-site-lib/factory_site` package (#324 / PR #328).
  - **About** tab: the pitch, how the factory works, who does the work, and why this approach (#325 / PR #331).
  - **Financials** tab with a planned-work forecast (replacing Backlog) and new dbt marts. `backlog.html` redirects to `financials.html#forecast` (#326 / PR #332).
  - **Data & Architecture** tab with a four-lane diagram and manifest-driven dbt lineage, contract, and decision cards. `dbt.html` redirects to `architecture.html#dbt` (#327 / PR #330).
  - Cloud-isolated security and parallel-scale visual on About, plus a **Local AI vs. Cloud ROI** break-even section on Financials (`#local-ai-roi`) (#334 / PR #335).
- [`.github/workflows/reusable-factory-site.yml`](.github/workflows/reusable-factory-site.yml), so product repos can build and publish the factory site through a caller workflow pinned at a semver tag (#156 / PR #336).

### Changed

- [`scripts/factory-cost.sh`](scripts/factory-cost.sh) and [`scripts/deepinfra-cost.sh`](scripts/deepinfra-cost.sh) now print `Cost: not measured` and exit cleanly for Cursor cloud agents and other non-owner runs without `DEEPINFRA_API_KEY`. Advice to keep a key in `~/.zshrc` was removed from the scripts and setup guides; the key belongs in the repo's GitHub Actions secrets (#329 / PR #333).

## [0.1.0] - 2026-12-09

The first planned tag is **v0.1.0** (not yet tagged). No tag is cut until the owner approves; see [docs/RELEASING.md](docs/RELEASING.md) and [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md). Product repos pin reusable workflows at a semver tag once the #156 pilot completes.

### Added

**Reusable workflows and adoption**

- Reference GitHub Actions bodies under [docs/reusable-workflows/](docs/reusable-workflows/README.md) (`reusable-opencode-spec.yml`, `reusable-opencode-run.yml`, `reusable-opencode-fix.yml`, `reusable-pr-check.yml`, `reusable-factory-site.yml`) with thin caller examples in `callers/`.
- [`scripts/factory-reusable-check.py`](scripts/factory-reusable-check.py) validates caller pins, `factory_ref`, and workflow shape offline.
- Repo bootstrap and drift: [`scripts/factory-init-repo.py`](scripts/factory-init-repo.py), [`scripts/factory-migrate-adopter.py`](scripts/factory-migrate-adopter.py), [`scripts/factory-sync-repos.py`](scripts/factory-sync-repos.py).
- [docs/PILOT_RUNBOOK.md](docs/PILOT_RUNBOOK.md) for end-to-end adopter verification before pinning `factory_ref`.

**Standalone factory site (four tabs)**

- [`scripts/factory-site.py`](scripts/factory-site.py): static **Architecture**, **Financials** (pacing, table sort, CSV export), **Backlog** (live text filter), and **dbt** (lineage from `manifest.json`); light/dark theme and print-friendly Architecture UX.
- [`scripts/factory-site-build.sh`](scripts/factory-site-build.sh) live pipeline; [`--offline`](scripts/factory-site-build.sh) / `--sample` builds from committed fixtures or any `--runs-dir` without live CI or dbt.
- [`scripts/factory-site-smoke.py`](scripts/factory-site-smoke.py) for offline HTML/SVG checks.
- Golden fixtures: [examples/sample-runs/](examples/sample-runs/) and [examples/minimal-product-repo/](examples/minimal-product-repo/) validated by [`scripts/test-examples.sh`](scripts/test-examples.sh).

**CFO dbt marts and data quality**

- Marts `mart_model_efficiency`, `mart_monthly_cfo`, `mart_spend_by_work_type` with forecast and run-rate companions (`fct_forecast_vs_actual`, `rpt_run_rate`).
- Singular dbt tests: `assert_cfo_monthly_matches_runs`, `assert_forecast_grain_unique`, `assert_model_efficiency_bounds`, `assert_token_counts_non_negative`.
- Factory site **Financials** splits **Coding** vs **Review** via `mart_spend_by_work_type`; empty-seed handling avoids null CFO headlines on fresh installs.

**Unified factory CLI and owner tooling**

- [`scripts/factory-cli.py`](scripts/factory-cli.py): **31** grouped commands — see [docs/CLI.md](docs/CLI.md).
- Readiness and release: [`scripts/factory-doctor.py`](scripts/factory-doctor.py) ([docs/DOCTOR.md](docs/DOCTOR.md)), [`scripts/factory-owner-pack.py`](scripts/factory-owner-pack.py), [`scripts/factory-release.py`](scripts/factory-release.py), [`scripts/factory-monthly-review.py`](scripts/factory-monthly-review.py) ([docs/MONTHLY_REVIEW.md](docs/MONTHLY_REVIEW.md)).
- Hygiene and policy: [`scripts/factory-decision-log.py`](scripts/factory-decision-log.py), [`scripts/factory-branch-cleanup.py`](scripts/factory-branch-cleanup.py), [`scripts/factory-models-check.py`](scripts/factory-models-check.py), [`scripts/factory-spec-check.py`](scripts/factory-spec-check.py), [`scripts/factory-check-docs.py`](scripts/factory-check-docs.py), [`scripts/factory-audit-workflows.py`](scripts/factory-audit-workflows.py).
- Spend and models: [`scripts/factory-cost-digest.py`](scripts/factory-cost-digest.py) ([docs/COST_DIGEST.md](docs/COST_DIGEST.md)), [`scripts/factory-model-scout.py`](scripts/factory-model-scout.py) ([docs/MODEL_SCOUTING.md](docs/MODEL_SCOUTING.md)), [`scripts/factory-critic-run.py`](scripts/factory-critic-run.py) ([docs/CRITIC_REVIEW.md](docs/CRITIC_REVIEW.md)).

**Factory core, dispatch, and `/oc` pipeline**

- [`.factory/mode.yml`](.factory/mode.yml) template vs product mode; path policy in [`scripts/opencode-artifact-scan.sh`](scripts/opencode-artifact-scan.sh) with expanded **PROTECTED_SCRIPTS** (listed via `opencode-artifact-scan.sh --list-protected`).
- Sandboxed worker tests: [`scripts/opencode-worker-test.sh`](scripts/opencode-worker-test.sh) — approved bash test entry for `/oc` workers besides git.
- **`factory:selected`** auto-dispatch via [`scripts/factory-selected-dispatch.py`](scripts/factory-selected-dispatch.py) (owner workflow paste in [docs/OWNER_WORKFLOW_SYNC.md](docs/OWNER_WORKFLOW_SYNC.md)).
- Complex-build **1-fix-round circuit breaker** in [`scripts/factory-fix-policy.py`](scripts/factory-fix-policy.py) via [`scripts/factory-run-review.py`](scripts/factory-run-review.py).
- Prior issue spend preflight [`scripts/factory-issue-spend.py`](scripts/factory-issue-spend.py); triage **`Recommendation:`** / **`Why:`** from [`scripts/factory-issue-triage.py`](scripts/factory-issue-triage.py); merge gate [`scripts/factory-merge.sh`](scripts/factory-merge.sh).
- Two-tier utilization waterfall in [`.factory/MODEL_ROUTING.md`](.factory/MODEL_ROUTING.md): DeepInfra `/oc` required, optional $0 Cursor Cloud Agent when pool headroom allows.
- Owner-only [`factory/budget.yml`](factory/budget.yml) and [`scripts/factory-budget-vars.py`](scripts/factory-budget-vars.py).
- DeepInfra prompt-cache tooling, routing report, critic packager, and consolidated offline harness [`scripts/test-all.sh`](scripts/test-all.sh) (**72** scripts, all passing offline).
- [`.github/workflows/approve-oc-runs.yml`](.github/workflows/approve-oc-runs.yml) for same-repo `oc/` branch CI hold approval.

**Docs, examples, and governance**

- Adoption map: [ADOPTING.md](ADOPTING.md), [docs/SETUP.md](docs/SETUP.md), [docs/INIT_REPO.md](docs/INIT_REPO.md), [docs/MIGRATING.md](docs/MIGRATING.md), [docs/OWNER_WORKFLOW_SYNC.md](docs/OWNER_WORKFLOW_SYNC.md), [docs/TRIAGE.md](docs/TRIAGE.md), [docs/PITCH_20S.md](docs/PITCH_20S.md), [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
- [CONTRIBUTING.md](CONTRIBUTING.md), GitHub issue templates, [LICENSE](LICENSE) (MIT), [SECURITY.md](SECURITY.md).
- Shell guardrails: [`scripts/test-shell-hygiene.sh`](scripts/test-shell-hygiene.sh).

### Changed

- [`scripts/pr-check.sh`](scripts/pr-check.sh) enforces issue refs, **AI disclosure**, DeepInfra **Cost:** lines, factory-run block fields, and harness **Verification** without FAIL.
- Reusable-workflow-first release in [docs/RELEASING.md](docs/RELEASING.md); product repos pin `factory_ref` at a template tag.
- [`scripts/harden-repo.sh`](scripts/harden-repo.sh) and [`scripts/protect-main.sh`](scripts/protect-main.sh): configurable flags and `--verify` ruleset drift checks ([`scripts/test-protect-main.sh`](scripts/test-protect-main.sh)).
- Owner workflow sync (#319, #320): [`pr-check.yml`](.github/workflows/pr-check.yml) runs six offline quality gates on every PR; the `/oc` build and fix agent jobs pin Python 3.12 (`actions/setup-python`) and install `requirements-factory.txt` (PyYAML, jsonschema), which fixes the `No module named 'yaml'` build failure; [`secret-scan.yml`](.github/workflows/secret-scan.yml) runs harden-runner (egress audit).
- [`approve-oc-runs.yml`](.github/workflows/approve-oc-runs.yml) gained a `workflow_run` trigger for held runs on same-repo `oc/` branches. It does not auto-approve bot-opened PRs (see Security).

### Fixed

- Harness Verification: `opencode-verify.sh` and spec lint reject masked pipes (`| head`, `| tail`); Python **3.14+** guard for dbt workflows (pin 3.12/3.13 per [docs/OWNER_WORKFLOW_SYNC.md](docs/OWNER_WORKFLOW_SYNC.md)).
- Factory site Financials headline math, build pipeline, and weekly budget alignment with dbt assertions.
- `/oc run` refuses empty owner instructions; spec linter requires **Bad inputs** on normal/high specs.
- [`scripts/factory-model-scout.py`](scripts/factory-model-scout.py) stderr prefix `model-scout:` for catalog errors (consistent with edge-case tests).

### Security

- [`scripts/factory-prepublic-check.py`](scripts/factory-prepublic-check.py) — tracked-content scan before public launch; [docs/PUBLIC_LAUNCH_RUNBOOK.md](docs/PUBLIC_LAUNCH_RUNBOOK.md) for owner cut checklist.
- [`scripts/factory-audit-workflows.py`](scripts/factory-audit-workflows.py) — unpinned actions, missing offline test steps, Python pin drift.
- [`scripts/harden-repo.sh`](scripts/harden-repo.sh) and [`scripts/protect-main.sh`](scripts/protect-main.sh) per [`.factory/repo-security-baseline.md`](.factory/repo-security-baseline.md).
- `approve-oc-runs` uses `pull_request_target` without PR code checkout; approves only same-repo `oc/` heads.
- Bot-opened `/oc` PRs: since GitHub's June 2026 change, `pull_request` runs on PRs created by `github-actions[bot]` are held for approval, and since December 2, 2026 `pull_request_target` is blocked by default in public repos. `approve-oc-runs` cannot auto-approve these runs, so the owner clicks **Approve workflows to run** on the PR; [`scripts/factory-kick-checks.sh`](scripts/factory-kick-checks.sh) (close + reopen as the owner) is the fallback.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) notes that the Actions secret `DEEPINFRA_API_KEY` must be inference-only, with a spend limit, and without the agents scope (#318, #321).
