#!/usr/bin/env bash
# Offline tests for spec-draft Verification on main (#382).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
fixtures="$root/tests/spec-verify-main"
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

unset GITHUB_ACTIONS GH_TOKEN GITHUB_TOKEN DEEPINFRA_API_KEY || true
export OC_VERIFY_SANDBOX=none

if ! "$py" -c "import yaml" 2>/dev/null; then
  echo "PyYAML is required" >&2
  exit 2
fi

fixed="$("$py" - <<'PY'
from pathlib import Path
import importlib.util
spec = importlib.util.spec_from_file_location(
    "v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
text = """## Verification
```bash
echo hi
Expected: output
```
"""
new, changed = mod.fix_expected_lines_in_verification(
    "<!-- factory-spec v1 -->\n---\nissue: 1\n---\n" + text)
print("1" if changed and "Expected:" in new and "Expected:" not in new.split("```bash")[1].split("```")[0] else "0")
PY
)"
if [ "$fixed" = 1 ]; then ok "autofix: Expected: moved out of bash fence"
else bad "autofix: Expected: in fence"; fi

flag_pass="$("$py" scripts/opencode-spec-verify-main.py "$fixtures/pass-on-main.md" --base "$root" 2>/dev/null || true)"
if [ "$flag_pass" = false ]; then ok "verify-main: passes on main -> false flag"
else bad "verify-main: pass-on-main flag=$flag_pass"; fi
set +e
err_pass="$("$py" scripts/opencode-spec-verify-main.py "$fixtures/pass-on-main.md" --base "$root" 2>&1 >/dev/null)"
set -e
if grep -q 'passed on current main' <<<"$err_pass"; then ok "verify-main: pass-on-main rejected with message"
else bad "verify-main: pass-on-main message"; echo "$err_pass"; fi

flag_fail="$("$py" scripts/opencode-spec-verify-main.py "$fixtures/fail-assert.md" --base "$root" 2>/dev/null)"
if [ "$flag_fail" = true ]; then ok "verify-main: assertion fail on main -> true flag"
else bad "verify-main: fail-assert flag=$flag_fail"; fi

set +e
py_out="$("$py" scripts/opencode-spec-verify-main.py "$fixtures/pytest-exit4.md" --base "$root" 2>&1)"
pe_rc=$?
set -e
if [ "$pe_rc" -ne 0 ] && grep -qiE 'pytest|collected 0|harness reason|not found|no module named pytest' <<<"$py_out"; then
  ok "verify-main: pytest missing / collection error rejected"
else bad "verify-main: pytest-exit4 rc=$pe_rc"; echo "$py_out"; fi

class_rc="$("$py" - <<'PY'
import importlib.util
import sys
from pathlib import Path
spec = importlib.util.spec_from_file_location(
    "v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
evidence = """Result: FAIL: 1 command(s) exited non-zero (block exit 4)
  FAILED line 1: exit 4: pytest tests/missing.py
--- output ---
ERROR: file or directory not found: tests/missing.py
"""
flag, err = mod.classify_verify_main(evidence, "code")
assert flag == "false" and err and "harness reason" in err.lower(), (flag, err)
PY
)"; class_rc=$?
if [ "$class_rc" -eq 0 ]; then ok "verify-main: pytest exit 4 classified invalid"
else bad "verify-main: exit 4 classify"; fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
wrap() { { echo "<!-- factory-spec v1 -->"; tail -n +2 "$1"; echo "<!-- end factory-spec -->"; } >"$2"; }
wrap "$fixtures/pass-on-main.md" "$work/out-pass.txt"
"$py" scripts/opencode-spec-draft.py build --log "$work/out-pass.txt" --issue 382 --out-dir "$work/out-pass" \
  --base "$root" >/dev/null 2>&1 || true
if [ "$(head -n 1 "$work/out-pass/spec-comment.md")" = '<!-- factory-spec-draft-failed v1 -->' ] \
  && grep -q 'passed on current main' "$work/out-pass/spec-comment.md"; then
  ok "spec-draft build: pass-on-main spec refused"
else bad "spec-draft build: pass-on-main"; head -15 "$work/out-pass/spec-comment.md" 2>/dev/null || true; fi

wrap "$fixtures/fail-assert.md" "$work/out-fail.txt"
"$py" scripts/opencode-spec-draft.py build --log "$work/out-fail.txt" --issue 382 --out-dir "$work/out-fail" \
  --base "$root" >/dev/null 2>&1 || true
if [ "$(head -n 1 "$work/out-fail/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qx 'verification_fails_on_main=true' "$work/out-fail/spec-meta.txt"; then
  ok "spec-draft build: fail-assert accepted draft"
else bad "spec-draft build: fail-assert"; head -10 "$work/out-fail/spec-meta.txt" 2>/dev/null; head -5 "$work/out-fail/spec-comment.md" 2>/dev/null; fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]