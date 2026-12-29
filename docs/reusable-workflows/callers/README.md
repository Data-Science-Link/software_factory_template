# Product-repo workflow callers

Paste files from this directory into **`.github/workflows/`** with the same filename. Each caller invokes a matching `reusable-*.yml` workflow in the template repository at a pinned semver tag.

| Caller | Required | Purpose |
| --- | --- | --- |
| `pr-check.yml` | yes | PR template, risk class, and hygiene gates |
| `opencode-run.yml` | for `/oc` builds | Owner-triggered build worker |
| `opencode-fix.yml` | for `/oc` fix | Owner-triggered fix worker |
| `opencode-spec.yml` | for `/oc spec` | Spec authoring worker |
| **`approve-oc-runs.yml`** | **yes when using `/oc`** | After `opencode-run` / `opencode-fix` complete, approves held `pr-check` / `secret-scan` runs on same-repo `oc/*` branches — including PRs opened by `github-actions[bot]` |
| `factory-site.yml` | optional | Factory dashboard / analytics site |

`approve-oc-runs.yml` is easy to skip during adoption because it does not run on issue comments. Product repos that run `/oc` **must** ship it on the default branch or bot-opened PRs stay in **Approve workflows to run** until a human clicks through. The template ships [`reusable-approve-oc-runs.yml`](../reusable-approve-oc-runs.yml) in `.github/workflows/` on tagged releases; callers pin the same semver on the `uses:` line and `factory_ref` as the other reusable workflows (see `approve-oc-runs.yml` in this directory).

`factory-init-repo.py --with-callers` copies every file here (substituting org, tag, and owner). To add only the approval workflow later, paste `approve-oc-runs.yml` and set your template org plus tag on the `uses:` line.

See also [../README.md](../README.md) and [INIT_REPO.md](../../INIT_REPO.md).