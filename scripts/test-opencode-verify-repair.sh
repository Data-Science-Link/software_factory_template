#!/usr/bin/env bash
# Offline tests for harness verification repair (#363, #400): guard, cost skip, same-session e2e.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export GIT_CONFIG_GLOBAL="$work/gitconfig"; : >"$GIT_CONFIG_GLOBAL"
export GIT_CONFIG_NOSYSTEM=1
git config --global user.name t
git config --global user.email t@t
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }
FAKE_KEY=fake-deepinfra-key-verify-repair

if grep -q 'verify_repair_run_opencode' scripts/opencode-agent-run.sh scripts/opencode-agent-fix.sh \
  && grep -q 'no OpenCode session id to continue' scripts/opencode-agent-run.sh scripts/opencode-agent-fix.sh; then
  ok "build/fix scripts wire same-session verify repair (#400)"
else
  bad "build/fix same-session verify repair wiring (#400)"
fi

# --- test guard: repair must not delete a line the first session left alone ---
guard_repo="$work/guard"
mkdir -p "$guard_repo/tests"
git -C "$guard_repo" init -q
printf 'def test_ok():\n    assert 1 == 1\n' >"$guard_repo/tests/test_old.py"
git -C "$guard_repo" add -A && git -C "$guard_repo" commit -qm base
base="$(git -C "$guard_repo" rev-parse HEAD)"
printf 'def test_ok():\n    assert 1 == 1\n\ndef test_new():\n    assert False\n' >"$guard_repo/tests/test_old.py"
git -C "$guard_repo" diff "$base" -- tests/test_old.py >"$work/first.patch"
printf 'def test_ok():\n    pass\n\ndef test_new():\n    assert False\n' >"$guard_repo/tests/test_old.py"
git -C "$guard_repo" diff "$base" -- tests/test_old.py >"$work/final.patch"
if (cd "$guard_repo" && "$py" "$root/scripts/verify-repair-test-guard.py" --base-ref "$base" \
  --first-patch "$work/first.patch" --final-patch "$work/final.patch"); then
  bad "guard rejects repair that weakens pre-existing assertion"
else
  ok "guard rejects repair that weakens pre-existing assertion"
fi

# --- run-quality zero_retries when verify_repair_attempts=1 ---
mkdir -p "$work/rec/usage"
echo '{"verify_repair_attempts": 1}' >"$work/rec/run-start.json"
cp tests/opencode-run-quality/session-good-build.json "$work/rec/usage/session-1.json"
OC_ARTIFACT_DIR="$work/art" mkdir -p "$work/art" && echo '{"verify_repair_attempts": 1}' >"$work/art/run-start.json"
out="$work/q.json"
OC_RECORD_DIR="$work/rec" OC_ARTIFACT_DIR="$work/art" "$py" scripts/opencode-run-quality.py --session-dir "$work/rec/usage" --role build --json >"$out"
if "$py" - "$out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["zero_retries"] is False, s
print("ok")
PY
then ok "scorecard zero_retries fails when verify_repair_attempts=1"
else bad "scorecard zero_retries with repair"; cat "$out"; fi

# --- e2e agent-run: fail verify then pass after repair ---
repo="$work/repo"
mkdir -p "$repo"
git ls-files -co --exclude-standard | tar -T - -cf - | tar -xf - -C "$repo"
(cd "$repo" && git init -q && git add -A && git commit -qm base)
"$py" scripts/opencode-build-context.py --from-json tests/oc-context/approved.json --out-dir "$work/ctx" >/dev/null
# Spec: verification runs pytest on a file the worker creates.
spec_copy="$work/ctx/spec.md"
python3 - "$spec_copy" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1])
text = p.read_text(encoding="utf-8")
if "## Verification" not in text:
    text += "\n## Verification\n```bash\ngrep -q 'assert 1 == 1' tests/repair_harness.py\n```\n"
else:
    text = text.split("## Verification")[0] + "## Verification\n```bash\ngrep -q 'assert 1 == 1' tests/repair_harness.py\n```\n"
p.write_text(text, encoding="utf-8")
PY

mkdir -p "$work/bin"
cat >"$work/bin/opencode" <<'FAKE'
#!/usr/bin/env bash
case "${1:-}" in
  run) ;;
  session)
    shift
    [ "${1:-}" = list ] && { printf '[{"id":"ses_fake_verify_repair"}]\n'; exit 0; }
    exit 0 ;;
  export)
    shift; shift
    while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done
    cat "${FAKE_EXPORT_PATH:?}"
    exit 0 ;;
  stats) exit 0 ;;
  *) exit 0 ;;
esac
shift
session_id=ses_fake_verify_repair
had_session=0
while [ $# -gt 0 ]; do
  case "$1" in
    --session) session_id="$2"; had_session=1; shift 2 ;;
    --format|--agent|--model) shift 2 ;;
    --pure) shift ;;
    -*) shift ;;
    *) break ;;
  esac
done
n=1
if [ -n "${FAKE_OC_CALLS:-}" ]; then
  n=0
  [ -f "$FAKE_OC_CALLS" ] && n="$(cat "$FAKE_OC_CALLS")"
  n=$((n + 1))
  printf '%s\n' "$n" >"$FAKE_OC_CALLS"
  if [ "$n" -eq 2 ]; then
    if [ "$had_session" -eq 0 ]; then
      echo "second opencode run must pass --session" >>"${FAKE_OC_SESSION_ERR:-/dev/stderr}"
      exit 2
    fi
    printf '%s\n' "$session_id" >"${FAKE_OC_SESSION_FILE:-}"
  fi
fi
if [ "$n" -eq 1 ]; then
  mkdir -p tests
  printf 'def test_broken():\n    assert 1 == 2\n' >tests/repair_harness.py
else
  printf 'def test_broken():\n    assert 1 == 1\n' >tests/repair_harness.py
fi
body="$(printf '## What I changed and why\n- session %s\n' "$n")"
printf '{"type":"session","id":"%s"}\n' "$session_id"
printf '{"type":"text","text":%s}\n' "$(python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <<<"$body")"
FAKE
chmod +x "$work/bin/opencode"

agent_run() {
  local art="$1"
  rm -rf "$art"
  mkdir -p "$art"
  cp "$work/ctx/"* "$art/"
  cp "$spec_copy" "$art/spec.md"
  sha="$(sha256sum <"$art/spec.md" | cut -d' ' -f1)"
  sed "s/^spec_sha256=.*/spec_sha256=${sha}/" "$art/context-meta.txt" >"$art/context-meta.txt.tmp" \
    && mv "$art/context-meta.txt.tmp" "$art/context-meta.txt"
  echo '{"prior_spend_usd": 0, "cap_usd": 1.0, "predicted_cost_usd": 0.05}' >"$art/run-start.json"
  (cd "$repo" && git reset -q --hard && git clean -qfd)
  local rc=0
  (cd "$repo" && PATH="$work/bin:$PATH" FAKE_OC_CALLS="$art/opencode-calls.txt" \
    FAKE_OC_SESSION_FILE="$art/repair-session-id.txt" \
    OC_INSTRUCTION='/oc run' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$art" OC_RECORD_DIR="${art}-record" \
    DEEPINFRA_API_KEY="$FAKE_KEY" OC_MODEL=deepseek-ai/DeepSeek-V4-Flash-0731 OC_VERIFY_SANDBOX=none OC_AGENT_BUDGET_SECONDS=900 \
    OC_VERIFY_RESERVE_SECONDS=120 FAKE_EXPORT_PATH="$root/tests/factory-usage/opencode-export-session-1.json" \
    bash scripts/opencode-agent-run.sh) >"$art.log" 2>&1 || rc=$?
  return "$rc"
}

art_ok="$work/ok"
if agent_run "$art_ok"; then
  if [ "$(cat "$art_ok/opencode-calls.txt" 2>/dev/null)" -eq 2 ] \
    && grep -q '^Result: PASS' "$art_ok/evidence.md" \
    && grep -qx 'verify_repair_attempts=1' "$art_ok/context-meta.txt" \
    && grep -q 'verify repair attempt (session' "$art_ok/opencode.log" \
    && grep -qx 'ses_fake_verify_repair' "$art_ok/repair-session-id.txt" 2>/dev/null; then
    ok "e2e: verification fail then repair passes (2 opencode calls, same session)"
  else
    bad "e2e success path"; cat "$art_ok.log"; head -20 "$art_ok/evidence.md" 2>/dev/null; cat "$art_ok/opencode-calls.txt" 2>/dev/null
  fi
else
  bad "e2e success path rc"; cat "$art_ok.log"
fi

# Repair still fails: continued session leaves test broken
cat >"$work/bin/opencode" <<'FAKE'
#!/usr/bin/env bash
case "${1:-}" in
  run) ;;
  session)
    shift
    [ "${1:-}" = list ] && { printf '[{"id":"ses_fake_verify_repair"}]\n'; exit 0; }
    exit 0 ;;
  export)
    shift; shift
    while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done
    cat "${FAKE_EXPORT_PATH:?}"
    exit 0 ;;
  stats) exit 0 ;;
  *) exit 0 ;;
esac
shift
session_id=ses_fake_verify_repair
while [ $# -gt 0 ]; do
  case "$1" in
    --session) session_id="$2"; shift 2 ;;
    --format|--agent|--model) shift 2 ;;
    --pure) shift ;;
    -*) shift ;;
    *) break ;;
  esac
done
n=1
if [ -n "${FAKE_OC_CALLS:-}" ]; then
  n=0
  [ -f "$FAKE_OC_CALLS" ] && n="$(cat "$FAKE_OC_CALLS")"
  n=$((n + 1))
  printf '%s\n' "$n" >"$FAKE_OC_CALLS"
fi
mkdir -p tests
printf 'def test_broken():\n    assert 1 == 2\n' >tests/repair_harness.py
body="$(printf '## What I changed and why\n- still broken %s\n' "$n")"
printf '{"type":"session","id":"%s"}\n' "$session_id"
printf '{"type":"text","text":%s}\n' "$(python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <<<"$body")"
FAKE
chmod +x "$work/bin/opencode"

art_fail="$work/fail"
set +e
agent_run "$art_fail"
rc=$?
set -e
if [ "$rc" -ne 0 ] && grep -q 'verification_failed' "$art_fail/agent-failure-reason.txt" 2>/dev/null \
  && grep -q '^Result: FAIL' "$art_fail/evidence.md" \
  && [ "$(cat "$art_fail/opencode-calls.txt" 2>/dev/null)" -eq 2 ]; then
  ok "e2e: repair still failing verification -> no PR (verification_failed)"
else
  bad "e2e fail path rc=$rc"; cat "$art_fail.log"; cat "$art_fail/agent-failure-reason.txt" 2>/dev/null; head "$art_fail/evidence.md" 2>/dev/null
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]