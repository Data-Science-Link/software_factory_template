# Software factory template

Portable method for repos where AI agents do most of the building and a human keeps the judgment calls. The playbook lives in `.factory/` as plain markdown so it survives model and tool changes.

## The loop (~20 seconds)

Read this once; use [ADOPTING.md](ADOPTING.md) to operate and [`.factory/FACTORY.md`](.factory/FACTORY.md) for the full playbook.

| Stage | What happens |
|---|---|
| **Ideas** | Work enters as a **GitHub issue** with a one-sentence outcome. Most issues stop here. |
| **Triage** | The **owner** selects what to build (`factory:selected` or “select #N” to the Factory Manager) and sets **complexity** (model) and **risk class** (merge gate). |
| **Short spec** | Every selected issue gets an approved **five-section spec** from [`.factory/templates/spec.md`](.factory/templates/spec.md): Goal, Files, Acceptance Criteria, Verification, Out of Scope. The harness fills routing metadata (`issue`, `risk`, `status`, `approved_by`, model, cost). |
| **Human review** | Approve the spec on the issue (Factory Manager for trivial/normal risk; **owner** for high). No build without an approved spec. |
| **Build** | Owner comments **`/oc spec`** when a draft helps, then **`/oc run`** — a GitHub Actions worker (OpenCode + DeepInfra) executes the spec on a branch. |
| **Review** | Factory Manager posts one **`Factory review`** on the PR; owner **`/oc fix`** on the bot branch for follow-ups. |
| **Verify** | The harness runs the spec’s **Verification** `bash` block in a clean sandbox; required CI (`pr-check`, `run-records`, `gitleaks`) must be green on the PR head. |
| **Ship** | Merge within authority by risk class ([ADOPTING.md](ADOPTING.md)); workers never merge. |
| **Monitor** | Watch post-merge deploy CI and scheduled jobs; fix reds promptly. |
| **Feedback** | Lessons land in [`.factory/DECISIONS.md`](.factory/DECISIONS.md), skills, or new issues — same rails next time. |

**Pitch card for peers:** [docs/PITCH_20S.md](docs/PITCH_20S.md). **Design narrative:** [`.factory/VISION.md`](.factory/VISION.md).

## Adopt in 3 steps (`v0.1.27`)

From a checkout of this repo. Install validators once: `pip install -r requirements-factory.txt`.

| Step | What to run | Read next |
|---|---|---|
| **1 — Preview** | Offline factory site from golden run records (no product repo, no network): `bash scripts/factory-site-build.sh --offline --runs-dir examples/sample-runs --now "2026-11-20 12:00:00"` then open `site/index.html`. | [examples/README.md](examples/README.md) |
| **2 — Bootstrap** | One-command adopter init (preview with `--dry-run` first): `python3 scripts/factory-init-repo.py --target /path/to/product-repo --owner YOUR_GITHUB_LOGIN --template-repo YOUR_ORG/software_factory_template --tag v0.1.27` | [docs/INIT_REPO.md](docs/INIT_REPO.md) · [examples/minimal-product-repo/](examples/minimal-product-repo/) |
| **3 — Verify** | Readiness and public hygiene: `python3 scripts/factory-doctor.py --repo-dir /path/to/product-repo --public` | [docs/SETUP.md](docs/SETUP.md) · [docs/PILOT_RUNBOOK.md](docs/PILOT_RUNBOOK.md) |

Template owners: [docs/PUBLIC_LAUNCH_RUNBOOK.md](docs/PUBLIC_LAUNCH_RUNBOOK.md), workflow paste queue [docs/OWNER_WORKFLOW_SYNC.md](docs/OWNER_WORKFLOW_SYNC.md), monthly spend [docs/MONTHLY_REVIEW.md](docs/MONTHLY_REVIEW.md). CLI index: `python3 scripts/factory-cli.py list` · [docs/CLI.md](docs/CLI.md).

## Doc map

| Topic | Doc |
|---|---|
| Day-to-day operation | [ADOPTING.md](ADOPTING.md) |
| New-repo setup | [docs/SETUP.md](docs/SETUP.md) |
| Playbook (triggers, roles, gates) | [`.factory/FACTORY.md`](.factory/FACTORY.md) |
| Bootstrap / migrate | [docs/INIT_REPO.md](docs/INIT_REPO.md) · [docs/MIGRATING.md](docs/MIGRATING.md) |
| Doctor / troubleshooting | [docs/DOCTOR.md](docs/DOCTOR.md) · [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) |
| Releases and tags | [docs/RELEASING.md](docs/RELEASING.md) |
| Spend and site | [docs/COST_DIGEST.md](docs/COST_DIGEST.md) · [factory/site/README.md](factory/site/README.md) |
| Reusable workflow pins | [docs/reusable-workflows/](docs/reusable-workflows/README.md) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) |

Optional **local open-weights** fallback (owner desktop, not the default cloud path): [`.factory/skills/local-open-weights-run.md`](.factory/skills/local-open-weights-run.md).