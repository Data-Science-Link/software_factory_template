#!/usr/bin/env bash
# Offline tests for scripts/opencode-spec-seed-context.py and spec session continue wiring.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

repo="$work/repo"
mkdir -p "$repo/scripts" "$repo/factory/x"
printf 'hello world\n' >"$repo/factory/x/hello.md"
printf '# worker\n' >"$repo/scripts/logging-helper.sh"
git -C "$repo" init -q
git -C "$repo" add -A
git -C "$repo" -c user.name=t -c user.email=t@t commit -qm base

printf '## Issue #99: Add logging\n\nTouch `scripts/logging-helper.sh` and factory/x/hello.md.\n' \
  >"$work/issue-context.md"

"$py" scripts/opencode-spec-seed-context.py --context "$work/issue-context.md" \
  --repo-root "$repo" --out-dir "$work/out" >"$work/seed.log"

if [ -f "$work/out/spec-seed.md" ] \
  && grep -q 'logging-helper.sh' "$work/out/spec-seed.md" \
  && grep -q 'factory/x/hello.md' "$work/out/spec-seed.md" \
  && grep -q 'git ls-files' "$work/out/spec-seed.md"; then
  ok "spec-seed includes tree and issue-linked paths"
else
  bad "spec-seed includes tree and issue-linked paths"
  cat "$work/out/spec-seed.md" 2>/dev/null || true
fi

if [ -f "$work/out/spec-seed-files.txt" ] && grep -q 'scripts/logging-helper.sh' "$work/out/spec-seed-files.txt"; then
  ok "spec-seed-files.txt lists excerpt paths"
else
  bad "spec-seed-files.txt lists excerpt paths"
fi

printf '{"type":"session","id":"ses_test_spec_continue"}\n{"type":"text","text":"<!-- factory-spec v1 -->\\n---\\nissue: 7\\n<!-- end factory-spec -->"}\n' \
  >"$work/run.jsonl"
if [ "$("$py" scripts/opencode-run-jsonl.py session-id "$work/run.jsonl")" = ses_test_spec_continue ]; then
  ok "jsonl session-id parser"
else
  bad "jsonl session-id parser"
fi

: >"$work/agent.log"
"$py" scripts/opencode-run-jsonl.py append-log "$work/run.jsonl" "$work/agent.log" >/dev/null
if grep -q 'factory-spec v1' "$work/agent.log"; then
  ok "jsonl append-log adds assistant text to harness log"
else
  bad "jsonl append-log adds assistant text to harness log"
fi

prot_missing=""
for req in scripts/opencode-run-jsonl.py scripts/opencode-spec-repair.sh scripts/opencode-spec-seed-context.py; do
  bash scripts/opencode-artifact-scan.sh --list-protected | grep -qxF "$req" \
    || prot_missing="$prot_missing $req"
done
if [ -z "$prot_missing" ]; then ok "spec harness scripts are PROTECTED_SCRIPTS"
else bad "spec harness scripts not protected:$prot_missing"; fi

if grep -q 'opencode-spec-seed-context.py' scripts/opencode-spec-run.sh \
  && grep -q 'opencode-run-jsonl.py' scripts/opencode-spec-run.sh \
  && grep -q 'spec_repair_with_step_config' scripts/opencode-spec-run.sh \
  && grep -q 'spec_repair_cost_ok' scripts/opencode-spec-run.sh \
  && grep -q -- '--session' scripts/opencode-spec-run.sh \
  && grep -q 'Step budget:' scripts/opencode-spec-run.sh; then
  ok "spec-run wires seed, step budget, session continue, and repair budget"
else
  bad "spec-run wiring"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]