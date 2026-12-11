# Skill: local-owner-setup

**One-time checklist for the human owner, on each computer that runs local open-weights issues (desktop Cursor + DeepInfra).** About 10 minutes. The owner does these steps, never an agent. Do `local-agent-safety.md` too; this list points to it where they overlap.

## 1. gh CLI

1. Install `gh` (https://cli.github.com).
2. Log in with a fine-grained token: only the factory repos; Contents, Issues and Pull requests read/write; Metadata read; no Workflows, no Administration. Steps: `local-agent-safety.md` part 2.
3. Run `gh auth setup-git` so `git push` uses the same login.
4. Check: `gh auth status`.

## 2. Hooks

1. Install gitleaks (`brew install gitleaks`, or the release binary on your PATH).
2. In each clone, run `scripts/install-hooks.sh` (pre-commit secret scan, pre-push block on `main`). Test it as in `local-agent-safety.md` part 1.

## 3. DeepInfra key

Factory DeepInfra keys live only in the repo's GitHub Actions secrets. The secret is `DEEPINFRA_API_KEY`: inference-only, with a per-key spend limit. `/oc` runs read it from Actions (`docs/SETUP.md`, `docs/TROUBLESHOOTING.md`). Cursor cloud agents run without those secrets and record `Cost: not measured (Cursor cloud agent)` on the PR.

`scripts/factory-cost.sh` skips with that one line and exits 0 in a Cursor cloud agent. It also skips when `DEEPINFRA_API_KEY` is absent in a non-owner context (a Cursor agent, GitHub Actions, or other CI) and the run is not a cloud agent, printing `Cost: not measured (DEEPINFRA_API_KEY absent)`. An owner shell with no key gets an error that points at the Actions secret.

`FACTORY_DEEPINFRA_KEY_NAME` is a repo variable (the key's name, not a secret). With one key, the cost script picks it when a measurement actually runs. With more than one and no name set, it stops and lists the names.

Never paste the key into chat, an issue, or a PR. Agents never read dotfiles or search the filesystem for the key.

## 4. Spending limit on the key

On the factory key stored as the GitHub Actions secret, set a per-key spending limit in the DeepInfra dashboard. It caps the worst case if the key leaks and backs up the per-issue cap. The key is inference-only (no agents scope).

## 5. Antivirus / endpoint protection

Keep it on (for example Bitdefender). If it blocks normal dev tools, add narrow exceptions only: the repo folder and the tools the loop uses (`git`, `gh`, `gitleaks`, the shell Cursor runs). Don't turn protection off.

## 6. Cursor command approvals

1. Allowlist only the commands in `local-open-weights-run.md` → Command allowlist. Never allow `gh pr merge`, any push to `main`, or `--no-verify`.
2. **Sandbox and Keychain:** Cursor's agent sandbox can't read the macOS Keychain, so `gh` says the token is invalid inside the agent even when `gh auth status` works in your terminal. Approve `gh` and `git push origin issue-*` (and `bash scripts/factory-cost.sh`, which calls `gh`) to run outside the sandbox one command at a time, or allowlist only those. Don't turn the sandbox off or auto-approve everything, and don't put the GitHub token in `~/.zshrc` (it covers all repos).

## Done when

`gh auth status` works, a fake-secret commit is blocked, the factory DeepInfra key exists only as the repo's GitHub Actions secret (inference-only, with a spend limit), and `do issue N` on a small issue runs without asking for anything outside the allowlist. A Cursor cloud agent records `Cost: not measured (Cursor cloud agent)` and does not stop because the key is absent.
