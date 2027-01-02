#!/usr/bin/env bash
# Offline tests for spec-draft Verification on main (#382).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
tpl="$root/tests/spec-verify-main/template.md"
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

unset GITHUB_ACTIONS GH_TOKEN GITHUB_TOKEN DEEPINFRA_API_KEY || true
export OC_VERIFY_SANDBOX=none

mk_spec() { # out files_block verify_cmd
  "$py" - "$tpl" "$1" "$2" "$3" <<'PY'
from pathlib import Path
import sys
tpl, out, files, verify = sys.argv[1:5]
text = Path(tpl).read_text(encoding="utf-8").replace("@@FILES@@", files).replace("@@VERIFY@@", verify)
Path(out).write_text(text, encoding="utf-8")
PY
}

chk() { # sets CHK_FLAG CHK_PROB CHK_WARN
  local spec="$1" wt="$2" base="$3"
  local -a lines
  mapfile -t lines < <("$py" - "$spec" "$wt" "$base" <<'PY'
import importlib.util, sys
from pathlib import Path
spec = importlib.util.spec_from_file_location("v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
text = Path(sys.argv[1]).read_text(encoding="utf-8")
flag, prob, warn = mod.check_verify_main(text, sys.argv[2], Path(sys.argv[3]))
print(flag)
print(prob)
print(warn)
PY
)
  CHK_FLAG="${lines[0]:-}"
  CHK_PROB="${lines[1]:-}"
  CHK_WARN="${lines[2]:-}"
}

fixed="$("$py" - <<'PY'
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
text = "## Verification\n```bash\necho hi\nExpected: x\n```\n"
new, ch = mod.fix_expected_lines_in_verification("<!-- factory-spec v1 -->\n---\n---\n" + text)
print("1" if ch and "Expected: x" in new and "Expected: x" not in new.split("```bash")[1].split("```")[0] else "0")
PY
)"
if [ "$fixed" = 1 ]; then ok "autofix: Expected: moved out of bash fence"
else bad "autofix: Expected: in fence"; fi

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mk_spec "$work/pass-on-main.md" '- Read: `AGENTS.md`' 'test -f AGENTS.md'
mk_spec "$work/fail-assert.md" '- Read: `AGENTS.md`' "grep -q 'ZZZ_ISSUE_382_VERIFY_SENTINEL' AGENTS.md"
mk_spec "$work/new-test.md" '- Create: `tests/spec-verify-main/planned_new_test.py`' \
  'python3 -m pytest tests/spec-verify-main/planned_new_test.py'
mk_spec "$work/bad-pytest.md" '- Read: `AGENTS.md`' \
  'python3 -m pytest tests/spec-verify-main/unplanned_missing_test.py'

chk "$work/pass-on-main.md" code "$root"
if [ "$CHK_FLAG" = false ] && grep -q 'passed on current main' <<<"$CHK_PROB"; then
  ok "verify-main: passes on main -> false flag"
else bad "verify-main: pass-on-main"; echo "$CHK_FLAG $CHK_PROB"; fi

chk "$work/fail-assert.md" code "$root"
if [ "$CHK_FLAG" = true ] && [ -z "$CHK_PROB" ]; then ok "verify-main: assertion fail on main -> true"
else bad "verify-main: fail-assert"; echo "$CHK_FLAG $CHK_PROB"; fi

chk "$work/new-test.md" code "$root"
if [ "$CHK_FLAG" = true ] && [ -z "$CHK_PROB" ]; then ok "verify-main: planned missing pytest file -> true"
else bad "verify-main: new-test-file"; echo "$CHK_FLAG $CHK_PROB"; fi

chk "$work/bad-pytest.md" code "$root"
if [ "$CHK_FLAG" = false ] && grep -qi 'harness reason' <<<"$CHK_PROB"; then
  ok "verify-main: unplanned pytest missing rejected"
else bad "verify-main: bad-pytest"; echo "$CHK_FLAG $CHK_PROB"; fi

chk "$work/pass-on-main.md" code "$work/not-a-git-dir"
if [ "$CHK_FLAG" = skipped ] && [ -n "$CHK_WARN" ] && [ -z "$CHK_PROB" ]; then
  ok "verify-main: non-git base skipped with warning"
else bad "verify-main: cant-run"; echo "FLAG=$CHK_FLAG WARN=$CHK_WARN PROB=$CHK_PROB"; fi

wrap() { { echo "<!-- factory-spec v1 -->"; tail -n +2 "$1"; echo "<!-- end factory-spec -->"; } >"$2"; }
wrap "$work/pass-on-main.md" "$work/out-pass.txt"
"$py" scripts/opencode-spec-draft.py build --log "$work/out-pass.txt" --issue 382 \
  --out-dir "$work/out-pass" --base "$root" >/dev/null 2>&1 || true
if [ "$(head -n 1 "$work/out-pass/spec-comment.md")" = '<!-- factory-spec-draft-failed v1 -->' ] \
  && grep -q 'passed on current main' "$work/out-pass/spec-comment.md"; then
  ok "spec-draft build: pass-on-main refused"
else bad "spec-draft build: pass-on-main"; head -12 "$work/out-pass/spec-comment.md" 2>/dev/null || true; fi

wrap "$work/fail-assert.md" "$work/out-fail.txt"
"$py" scripts/opencode-spec-draft.py build --log "$work/out-fail.txt" --issue 382 \
  --out-dir "$work/out-fail" --base "$root" >/dev/null 2>&1 || true
if [ "$(head -n 1 "$work/out-fail/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qx 'verification_fails_on_main=true' "$work/out-fail/spec-meta.txt"; then
  ok "spec-draft build: fail-assert accepted"
else bad "spec-draft build: fail-assert"; head -8 "$work/out-fail/spec-meta.txt" 2>/dev/null; fi

mkdir -p "$work/nogit"
"$py" scripts/opencode-spec-draft.py build --log "$work/out-fail.txt" --issue 382 \
  --out-dir "$work/nogit" --base "$work/nogit" >/dev/null 2>&1 || true
if grep -q 'Verification on main warning:' "$work/nogit/spec-comment.md" \
  && ! grep -q NameError "$work/nogit/spec-comment.md"; then
  ok "spec-draft build: cant-run posts warning not crash"
else bad "spec-draft build: cant-run warning"; head -10 "$work/nogit/spec-comment.md" 2>/dev/null; fi

"$py" - <<'PY'
import importlib.util
from pathlib import Path
spec = importlib.util.spec_from_file_location("v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
stub = "<!-- factory-spec v1 -->\n---\nwork_type: code\n---\n## Files\n## Verification\n```bash\nfalse\n```\n"
evidence = "Result: FAIL: timed out after 60s\n--- output ---\n"
flag, err = mod.classify_verify_main(evidence, "code", stub, Path("."))
assert flag == "false" and "harness reason" in err.lower(), (flag, err)
evidence2 = "Result: FAIL\n  FAILED line 1: exit 127: missingcmd\n--- output ---\ncommand not found in doc\n"
flag2, err2 = mod.classify_verify_main(evidence2, "code", stub, Path("."))
assert flag2 == "false" and "127" in err2, (flag2, err2)
planned_stub = (
    "<!-- factory-spec v1 -->\n---\nwork_type: code\n---\n## Files\n"
    "- Create: `tests/spec-verify-main/planned_new_test.py`\n## Verification\n```bash\n"
    "missingcmd-394\npython3 -m pytest tests/spec-verify-main/planned_new_test.py\n```\n"
)
evidence3 = (
    "Result: FAIL\n  FAILED line 1: exit 127: missingcmd-394\n--- output ---\n"
    "tests/spec-verify-main/planned_new_test.py: no such file\n"
)
flag3, err3 = mod.classify_verify_main(evidence3, "code", planned_stub, Path("."))
assert flag3 == "false" and "127" in err3, (flag3, err3)
PY
ok "verify-main: timeout and exit 127 invalid; prose not counted as 127"
ok "verify-main: exit 127 before planned-new-test exception (#394)"

"$py" - <<'PY'
import importlib.util
import time
from pathlib import Path

spec = importlib.util.spec_from_file_location("v", Path("scripts/opencode-spec-verify-main.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

fixture = Path("tests/spec-verify-main/multiline-verify-block.bash")
block = fixture.read_text(encoding="utf-8") if fixture.is_file() else ""
if not block.strip():
    lines = [
        "# perspectiverse-style long Verification bash (regression for catastrophic regex backtrack)",
    ]
    for i in range(120):
        lines.append(f"echo 'step {i}'")
        lines.append("  " + "arg " * 40)
        if i % 17 == 0:
            lines.append("pytest -q --co -q 2>/dev/null || true")
    lines.append("python3 -m pytest tests/conftest.py tests/integration/test_pilot.py")
    lines.append("bash scripts/test-something.sh")
    block = "\n".join(lines)

t0 = time.monotonic()
paths = mod.pytest_targets(block)
elapsed = time.monotonic() - t0
assert elapsed < 1.0, f"pytest_targets took {elapsed:.2f}s"
assert "tests/integration/test_pilot.py" in paths
stub = (
    "<!-- factory-spec v1 -->\n---\nwork_type: code\n---\n## Files\n"
    "- Create: `tests/integration/test_pilot.py`\n## Verification\n```bash\n"
    + block
    + "\n```\n"
)
rows = mod._pytest_target_rows(stub, Path("."))
assert any(r[0] == "tests/integration/test_pilot.py" and r[1] for r in rows)
assert time.monotonic() - t0 < 1.0
PY
ok "verify-main: multiline pytest block finishes in under 1s"

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]