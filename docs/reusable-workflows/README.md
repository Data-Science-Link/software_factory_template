# Reusable factory workflows (single management)

Product repositories stop copying factory `scripts/`, shared `.factory/` skills, and workflow bodies. They keep thin caller workflows under `.github/workflows/` that invoke versioned reusable workflows in this template repository. At run time the reusable workflow checks out this template at the pinned tag and installs tooling into the product workspace; secrets stay in the product repo and flow through `secrets: inherit`.

## Layout

| Path | Purpose |
|------|---------|
| `reusable-*.yml` | Owner-paste bodies for `.github/workflows/reusable-*.yml` **in this template repo** (`on: workflow_call`). |
| `callers/*.yml` | Owner-paste thin triggers for **product** repos (issue comment, pull request, push, `workflow_run`, and so on). |

`callers/approve-oc-runs.yml` listens for completed `opencode-run` / `opencode-fix` and calls `reusable-approve-oc-runs.yml`. Product adopters need this caller on the default branch so bot-opened `/oc` PRs are not stuck in **Approve workflows to run** (see [`callers/README.md`](callers/README.md)). The template repo itself ships a non-reusable [`.github/workflows/approve-oc-runs.yml`](../../.github/workflows/approve-oc-runs.yml) that listens to `opencode-spike` and `opencode-fix`.

Callers pin a semver tag on both the `uses:` line and `with.factory_ref`, for example `@v0.1.8` and `factory_ref: v0.1.8`.

### `factory-site` and GitHub Pages

`reusable-factory-site.yml` resolves **deploy mode** at run time:

| Mode | Behavior (public repos) |
| --- | --- |
| `auto` (default) | **Standalone** when no other workflow under `.github/workflows/` uses `actions/deploy-pages` (except `factory-site.yml`). **Artifact-only** when one does. |
| `standalone` | Factory dashboard is the GitHub Pages site (`actions/deploy-pages`). |
| `artifact-only` | Uploads `factory-site-bundle` only; no `deploy-pages`. Build uses relative asset/nav paths only (no `<base>` tag), so the bundle works under `/<repo>/factory/` on Project Pages. |

v0.1.5’s `deploy_pages: false` on the caller still works when `deploy_mode` is `auto` (forces artifact-only).

When mode is artifact-only, add the steps in [`snippets/pages-merge-factory-bundle.yml`](snippets/pages-merge-factory-bundle.yml) to the product `pages.yml` so the bundle lands under `<dist>/factory/` before deploy. Use `scripts/factory-merge-pages-bundle.sh` (installed from the template on factory-site runs) or vendor that script in the product repo.

## Owner steps (template repo)

1. Paste each file from `docs/reusable-workflows/reusable-*.yml` into `.github/workflows/` with the same filename (workflow scope required). For **v0.1.6+**, `reusable-factory-site.yml` also ships under `owner-paste/v0.1.6/reusable-factory-site.yml` (update the path when a release requires an owner paste) until the live workflow is updated in place.
2. Cut an annotated semver tag when [RELEASING.md](../RELEASING.md) is satisfied and required checks are green.
3. While this repository is **private**, set **Settings → Actions → General → Access** to allow workflows to be used by other repositories owned by the same account. That requirement goes away after the template is public (see security baseline #44).

## Owner steps (product repo)

1. Remove copied factory `scripts/` and shared `.factory/` trees (keep per-repo config only; see below).
2. Paste the matching files from `docs/reusable-workflows/callers/` into `.github/workflows/`.
3. Replace every `YOUR_OWNER_GITHUB_LOGIN` with the account that may run `/oc` commands, and `YOUR_ORG` with the org or user that owns the template repository.
4. Set `DEEPINFRA_API_KEY` and repo variable `FACTORY_DEEPINFRA_KEY_NAME` in the product repo (names only; never commit values).
5. Align the pinned tag on each `uses:` line and matching `factory_ref:` with the template release you want.

## What stays local in a product repo

- `.factory/models.yaml` overrides (if any) and product-specific specs under `factory/specs/`
- `AGENTS.md`, product `DECISIONS.md`, and application source
- GitHub secrets and variables for that repo

Shared factory method files (`FACTORY.md`, skills, `scripts/`, and so on) are fetched from the template tag at workflow run time.

## Rollback

Revert the sync PR that bumped the pinned tag (one line per caller workflow). No other product-repo edits are required.

## Adopter upgrade and fleet sync

After a new template tag:

1. **Contract validation** (template repo, before tagging or opening sync PRs):

   ```bash
   python3 scripts/factory-reusable-check.py --strict
   ```

2. **Drift check** (read-only; no branches or PRs):

   ```bash
   python3 scripts/factory-sync-repos.py \
     --repos-file factory/adopters.txt \
     --tag v0.2.0 \
     --check --json
   ```

   JSON `summary` counts adopters as `up_to_date`, `outdated`, `missing_pins`, or `error`. `missing_pins` means no reusable-workflow caller was found under `.github/workflows/`.

3. **Open sync PRs** (one per product repo that is outdated):

   ```bash
   python3 scripts/factory-sync-repos.py \
     --repos-file factory/adopters.txt \
     --tag v0.2.0 \
     --dry-run
   python3 scripts/factory-sync-repos.py \
     --repos-file factory/adopters.txt \
     --tag v0.2.0
   ```

See [RELEASING.md](../RELEASING.md) for approval gates. The adopters file skips blank lines and `#` comments; duplicate `owner/repo` lines are ignored once.

## Offline contract check

Before cutting a release tag or opening a sync PR, validate that each `reusable-*.yml` template and its paired `callers/<name>.yml` agree on pins, `workflow_call` inputs and secrets, and least-privilege `permissions:` (callers keep `permissions: {}` at workflow scope and grant the reusable union on the calling job):

```bash
python3 scripts/factory-reusable-check.py --strict
```

`--json` emits deterministic machine-readable findings; `--dir <path>` lints a fixture tree (see `scripts/test-factory-reusable-check.sh`).

Contract checks include:

- Callers must not contain hardcoded personal org slugs (`Data-Science-Link`); only `YOUR_ORG/software_factory_template` or `{{TEMPLATE_REPO}}` placeholders.
- Callers must use top-level `permissions: {}` and declare explicit job-level scopes on the job that `uses:` the reusable workflow; reusables declare scoped permissions per job (never `write-all`).
- Each caller job’s `permissions:` must match the union of its reusable workflow’s job permissions (enforced by `caller_job_permissions` in the checker).
- Each caller’s `with:` / `secrets:` must match its paired reusable `workflow_call` contract.

Callers keep `YOUR_ORG/software_factory_template` on the `uses:` line; reusable bodies use `"{{TEMPLATE_REPO}}"` for template checkout steps. `scripts/factory-init-repo.py` and `scripts/factory-migrate-adopter.py` substitute the real `org/repo` at scaffold time.