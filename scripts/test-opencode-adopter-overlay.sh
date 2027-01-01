#!/usr/bin/env bash
# Adopter-repo overlay (#361): untracked template files and factory-template/ stay out of
# changes.patch; the worker's real edits and the spec file stay in; artifact-scan passes.
# Also checks template-repo staging still keeps edits to tracked scripts/.factory files.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
if ! "$py" -c "import yaml" 2>/dev/null; then
  echo "PyYAML is required (pip install -r requirements-factory.txt, or set FACTORY_PYTHON)." >&2
  exit 2
fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export GIT_CONFIG_GLOBAL="$work/gitconfig"; : >"$GIT_CONFIG_GLOBAL"
export GIT_CONFIG_NOSYSTEM=1
git config --global user.name t; git config --global user.email t@t
unset GITHUB_OUTPUT GITHUB_STEP_SUMMARY GH_TOKEN GITHUB_TOKEN GITHUB_ACTIONS || true
export OC_MODEL=deepseek-ai/DeepSeek-V4-Flash-0731
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }
FAKE_KEY="fake-deepinfra-key-overlay-$RANDOM$RANDOM"

"$py" scripts/opencode-build-context.py --from-json tests/oc-context/approved.json --out-dir "$work/ctx" >/dev/null

mkdir -p "$work/bin"
cat >"$work/bin/opencode" <<'FAKE'
#!/usr/bin/env bash
case "${1:-}" in
session)
  shift
  [ "${1:-}" = list ] && { printf '[{"id":"ses_fake_overlay"}]\n'; exit 0; }
  exit 0 ;;
export)
  shift; shift
  while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done
  cat "${FAKE_EXPORT_PATH:?}"
  exit 0 ;;
stats) exit 0 ;;
esac
mkdir -p factory/x
echo hello >factory/x/hello.md
printf '## What I changed and why\n- Added factory/x/hello.md\n'
FAKE
chmod +x "$work/bin/opencode"

# --- relocate: checkout dir moves out of the product work tree ---
reloc="$work/reloc-ws"
mkdir -p "$reloc/factory-template/scripts"
echo marker >"$reloc/factory-template/scripts/opencode-artifact-scan.sh"
export RUNNER_TEMP="$work/runner-temp"
mkdir -p "$RUNNER_TEMP"
: >"$work/github.env"
if dest="$(GITHUB_WORKSPACE="$reloc" GITHUB_ENV="$work/github.env" FACTORY_TEMPLATE_DIR= \
    bash "$root/scripts/factory-template-overlay.sh" relocate)" \
  && [ ! -e "$reloc/factory-template" ] \
  && [ -f "$RUNNER_TEMP/factory-template/scripts/opencode-artifact-scan.sh" ] \
  && grep -q "FACTORY_TEMPLATE_DIR=$RUNNER_TEMP/factory-template" "$work/github.env"; then
  ok "relocate: factory-template moved to RUNNER_TEMP and recorded in GITHUB_ENV"
else
  bad "relocate: factory-template moved to RUNNER_TEMP"
  echo "dest=${dest:-}"
  cat "$work/github.env" || true
fi

# --- adopter repo: zero-touch install, leftover factory-template checkout ---
adopter="$work/adopter"
mkdir -p "$adopter/src" "$adopter/.factory"
echo 'print("product")' >"$adopter/src/app.py"
printf 'mode: product\n' >"$adopter/.factory/mode.yml"
git init -q "$adopter"
git -C "$adopter" add src/app.py .factory/mode.yml
git -C "$adopter" commit -qm base

# Leave a nested template checkout in the work tree (the live failure mode) AND overlay files.
mkdir -p "$adopter/factory-template"
git -C "$adopter/factory-template" init -q
echo template >"$adopter/factory-template/README.md"
git -C "$adopter/factory-template" add README.md
git -C "$adopter/factory-template" commit -qm template
export GITHUB_WORKSPACE="$adopter"
export FACTORY_TEMPLATE_DIR="$root"
export FACTORY_OVERLAY_MANIFEST="$work/adopter-overlay-manifest.txt"
(
  cd "$adopter"
  bash "$root/scripts/factory-template-overlay.sh" install
)

if [ ! -e "$adopter/scripts" ] && [ ! -e "$adopter/.factory/skills" ] \
  && [ ! -e "$adopter/opencode.json" ] \
  && grep -q '^# worktree ' "$FACTORY_OVERLAY_MANIFEST" \
  && ! grep -q '^scripts/' "$FACTORY_OVERLAY_MANIFEST"; then
  ok "install: zero-touch; adopter tree has no copied template scripts/skills/opencode.json"
else
  bad "install: overlay mutated the adopter tree"
  ls -la "$adopter" "$adopter/.factory" || true
  head -20 "$FACTORY_OVERLAY_MANIFEST" || true
fi

# Precondition: naive git add still stages a leftover factory-template checkout, not overlay copies.
(
  cd "$adopter"
  git add -A
  staged="$(git diff --cached --name-only)"
  git reset -q
  printf '%s\n' "$staged" >"$work/naive-staged.txt"
)
if grep -q '^factory-template' "$work/naive-staged.txt" && ! grep -q '^scripts/test-opencode-spec.sh$' "$work/naive-staged.txt"; then
  ok "precondition: naive git add stages leftover factory-template, not template scripts"
else
  bad "precondition: naive git add staging"
  cat "$work/naive-staged.txt"
fi

art="$work/art"
mkdir -p "$art"
cp "$work/ctx/"* "$art/"
set +e
(
  cd "$adopter"
  PATH="$work/bin:$PATH" FAKE_EXPORT_PATH="$root/tests/factory-usage/opencode-export-session-1.json" \
    OC_INSTRUCTION='/oc run' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$art" \
    DEEPINFRA_API_KEY="$FAKE_KEY" OC_VERIFY_SANDBOX=none \
    bash "$FACTORY_TEMPLATE_DIR/scripts/opencode-agent-run.sh"
) >"$work/agent.log" 2>&1
rc=$?
set -e
if [ "$rc" -eq 0 ]; then
  ok "agent-run: adopter overlay run completed"
else
  bad "agent-run: adopter overlay run rc=$rc"
  cat "$work/agent.log"
fi

patch="$art/changes.patch"
if [ -f "$patch" ] \
  && grep -q '^+++ b/factory/x/hello.md' "$patch" \
  && grep -q '^+++ b/factory/specs/issue-7.md' "$patch" \
  && ! grep -q 'factory-template' "$patch" \
  && ! grep -q '^+++ b/scripts/test-opencode-spec.sh' "$patch" \
  && ! grep -q '^+++ b/.factory/skills/' "$patch" \
  && ! grep -q '^+++ b/.factory/schemas/' "$patch"; then
  ok "changes.patch: worker files + spec only; overlay and factory-template excluded"
else
  bad "changes.patch contents"
  grep -E '^diff --git ' "$patch" 2>/dev/null | head -40 || true
fi

# Worker-created scripts/ file must survive unstage.
(
  cd "$adopter"
  mkdir -p scripts
  printf '%s\n' '#!/usr/bin/env bash' 'echo adopter-new' >scripts/adopter-new-tool.sh
  git add -A -- . ":(exclude)factory-template" ":(exclude)factory-template/**"
  bash "$FACTORY_TEMPLATE_DIR/scripts/factory-template-overlay.sh" unstage
  git diff --cached --name-only >"$work/adopter-staged-after-new-script.txt"
  git reset -q
  rm -rf scripts
)
if grep -qx 'scripts/adopter-new-tool.sh' "$work/adopter-staged-after-new-script.txt" \
  && ! grep -q '^scripts/test-' "$work/adopter-staged-after-new-script.txt"; then
  ok "unstage: keeps a worker-created scripts/ file"
else
  bad "unstage: worker-created scripts/ file"
  cat "$work/adopter-staged-after-new-script.txt"
fi

if [ -f "$patch" ] && bash "$root/scripts/opencode-artifact-scan.sh" "$patch" >"$work/scan.log" 2>&1; then
  ok "artifact-scan: adopter changes.patch passes"
else
  bad "artifact-scan: adopter changes.patch"
  cat "$work/scan.log" 2>/dev/null || true
fi

# Publish staging: overlay files still on disk must not be committed.
pub="$work/publish"
mkdir -p "$pub"
git clone -q "$adopter" "$pub/repo" 2>/dev/null || {
  mkdir -p "$pub/repo"
  git -C "$adopter" archive HEAD | tar -x -C "$pub/repo"
  git -C "$pub/repo" init -q
  git -C "$pub/repo" add src/app.py
  git -C "$pub/repo" commit -qm base
}
# Recreate the publish workspace the way the reusable workflow does: product checkout + overlay.
rm -rf "$pub/repo"
mkdir -p "$pub/repo/src" "$pub/repo/.factory"
echo 'print("product")' >"$pub/repo/src/app.py"
printf 'mode: product\n' >"$pub/repo/.factory/mode.yml"
git -C "$pub/repo" init -q
git -C "$pub/repo" add src/app.py .factory/mode.yml
git -C "$pub/repo" commit -qm base
export GITHUB_WORKSPACE="$pub/repo"
export FACTORY_TEMPLATE_DIR="$root"
export FACTORY_OVERLAY_MANIFEST="$work/publish-overlay-manifest.txt"
(
  cd "$pub/repo"
  bash "$root/scripts/factory-template-overlay.sh" install
  git checkout -q -b oc/issue-7-sim
  git apply --check "$patch"
  git apply "$patch"
  git add -A -- . ":(exclude)factory-template" ":(exclude)factory-template/**"
  bash "$FACTORY_TEMPLATE_DIR/scripts/factory-template-overlay.sh" unstage
  git commit -qm publish
)
committed="$(git -C "$pub/repo" diff-tree --no-commit-id --name-only -r HEAD | sort)"
if printf '%s\n' "$committed" | grep -qx 'factory/x/hello.md' \
  && printf '%s\n' "$committed" | grep -qx 'factory/specs/issue-7.md' \
  && ! printf '%s\n' "$committed" | grep -q '^scripts/test-' \
  && ! printf '%s\n' "$committed" | grep -q '^factory-template' \
  && ! printf '%s\n' "$committed" | grep -q '^.factory/skills/'; then
  ok "publish staging: commit contains worker files + spec, not overlay trees"
else
  bad "publish staging commit files"
  printf '%s\n' "$committed"
fi

# --- template repo: tracked scripts/.factory files stay stageable ---
tmpl="$work/template"
mkdir -p "$tmpl"
git -C "$root" ls-files -co --exclude-standard | tar -C "$root" -T - -cf - | tar -xf - -C "$tmpl"
git -C "$tmpl" init -q
git -C "$tmpl" add -A
git -C "$tmpl" commit -qm base
export GITHUB_WORKSPACE="$tmpl"
export FACTORY_TEMPLATE_DIR="$root"
export FACTORY_OVERLAY_MANIFEST="$work/template-overlay-manifest.txt"
(
  cd "$tmpl"
  bash "$root/scripts/factory-template-overlay.sh" install
)
if ! grep -q '^scripts/opencode-agent-run.sh$' "$FACTORY_OVERLAY_MANIFEST"; then
  ok "template install: tracked scripts are not listed as untracked overlay"
else
  bad "template install: tracked script appeared in overlay manifest"
fi

art2="$work/art2"
mkdir -p "$art2"
cp "$work/ctx/"* "$art2/"
cat >"$work/bin/opencode" <<'FAKE'
#!/usr/bin/env bash
case "${1:-}" in
session)
  shift
  [ "${1:-}" = list ] && { printf '[{"id":"ses_fake_overlay"}]\n'; exit 0; }
  exit 0 ;;
export)
  shift; shift
  while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done
  cat "${FAKE_EXPORT_PATH:?}"
  exit 0 ;;
stats) exit 0 ;;
esac
mkdir -p factory/x
echo tracked-edit >factory/x/hello.md
# Edit a tracked, non-protected script comment so the template-repo patch keeps it.
printf '\n# overlay-test-marker\n' >>scripts/opencode-prompt.sh
printf '## What I changed and why\n- edited a tracked script and added factory/x/hello.md\n'
FAKE
chmod +x "$work/bin/opencode"
set +e
(
  cd "$tmpl"
  PATH="$work/bin:$PATH" \
    OC_INSTRUCTION='/oc run' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$art2" \
    DEEPINFRA_API_KEY="$FAKE_KEY" OC_VERIFY_SANDBOX=none \
    bash scripts/opencode-agent-run.sh
) >"$work/agent2.log" 2>&1
rc=$?
set -e
if [ "$rc" -eq 0 ] && grep -q '^+++ b/scripts/opencode-prompt.sh' "$art2/changes.patch" \
  && grep -q 'overlay-test-marker' "$art2/changes.patch" \
  && grep -q '^+++ b/factory/x/hello.md' "$art2/changes.patch"; then
  ok "template repo: tracked script edit and worker file stay in changes.patch"
else
  bad "template repo staging rc=$rc"
  cat "$work/agent2.log"
  grep -E '^diff --git ' "$art2/changes.patch" 2>/dev/null | head || true
fi

# GitHub Actions rejects ${{ runner.* }} in workflow-level or job-level env (v0.1.13 startup failure).
runner_env_hits="$("$py" - <<'PY'
import pathlib, sys
try:
    import yaml
except ImportError:
    print("NOYAML")
    sys.exit(0)
bad = []
roots = [pathlib.Path(".github/workflows"), pathlib.Path("docs/reusable-workflows")]
for root in roots:
    if not root.is_dir():
        continue
    for path in sorted(root.glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            continue
        def check(env, where, path=path):
            if not isinstance(env, dict):
                return
            for key, val in env.items():
                if isinstance(val, str) and "${{ runner." in val:
                    bad.append(f"{path}: {where}.{key}")
        check(data.get("env"), "workflow.env")
        jobs = data.get("jobs") or {}
        if isinstance(jobs, dict):
            for jid, job in jobs.items():
                if isinstance(job, dict):
                    check(job.get("env"), f"jobs.{jid}.env")
print("\n".join(bad))
PY
)"
if [ "$runner_env_hits" = "NOYAML" ]; then
  bad "workflow runner env scan: PyYAML missing"
elif [ -z "$runner_env_hits" ]; then
  ok "workflows: no \${{ runner.* }} in workflow-level or job-level env"
else
  bad "workflows: runner context in job/workflow env"
  printf '%s\n' "$runner_env_hits"
fi
# Synthetic fixture: a job-level runner.temp env must be detected.
mkdir -p "$work/wf"
cat >"$work/wf/bad.yml" <<'YAML'
name: bad
on: workflow_call
jobs:
  publish:
    runs-on: ubuntu-latest
    env:
      FACTORY_TEMPLATE_DIR: ${{ runner.temp }}/factory-template
    steps:
      - run: echo hi
YAML
if "$py" - "$work/wf/bad.yml" <<'PY'
import sys, yaml
data = yaml.safe_load(open(sys.argv[1], encoding="utf-8"))
env = data["jobs"]["publish"]["env"]
sys.exit(0 if "${{ runner." in env["FACTORY_TEMPLATE_DIR"] else 1)
PY
then
  ok "workflow runner env scan detects a synthetic job-level runner.temp"
else
  bad "workflow runner env scan missed synthetic runner.temp"
fi

if [ "$failed" -gt 0 ]; then
  echo "test-opencode-adopter-overlay: $failed failure(s), $passed passed"
  exit 1
fi
echo "test-opencode-adopter-overlay: $passed passed"
