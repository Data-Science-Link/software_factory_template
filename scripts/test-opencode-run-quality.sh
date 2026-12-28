#!/usr/bin/env bash
# Offline tests for scripts/opencode-run-quality.py (#363). No network, no model calls.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
score="$root/scripts/opencode-run-quality.py"
fix="$root/tests/opencode-run-quality"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

run() {
  set +e
  "$py" "$score" "$@" >"$work/out" 2>"$work/err"
  local rc=$?
  set -e
  printf '%s' "$rc" >"$work/rc"
}

# Good build session
run --session "$fix/session-good-build.json" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
s = d["session"]
assert s["session_good"] is True, s
assert s["tool_calls"] == 2
assert s["steps"] == 1
assert s["visible_text_chars"] > 0
print("ok")
PY
then
  ok "good build session scores session_good"
else
  bad "good build session scores session_good"
  cat "$work/out" "$work/err" || true
fi

# Narration-only spec session fails
run --session "$fix/session-narration-spec.json" --role spec --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
s = d["session"]
assert s["session_good"] is False, s
assert s["checks"]["no_monologue"] is False
assert s["tool_calls"] == 0
print("ok")
PY
then
  ok "narration-only spec session fails no_monologue (#358 shape)"
else
  bad "narration-only spec session fails no_monologue"
  cat "$work/out" "$work/err" || true
fi

# Good spec session
run --session "$fix/session-good-spec.json" --role spec --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["session_good"] is True, s
print("ok")
PY
then
  ok "good spec session scores session_good"
else
  bad "good spec session scores session_good"
  cat "$work/out" "$work/err" || true
fi

# Passing run record is a good run
run --record tests/run-records/pass-pr-opened.json --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["record"]
assert r["good"] is True, r
assert r["checks"]["first_pass_success"] is True
assert r["checks"]["gate_passed"] is True
print("ok")
PY
then
  ok "pass-pr-opened record is a good run"
else
  bad "pass-pr-opened record is a good run"
  cat "$work/out" "$work/err" || true
fi

# Failed / unmeasured record is not good
run --record tests/run-records/pass-failed-no-pr.json --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["record"]
assert r["good"] is False, r
assert r["checks"]["first_pass_success"] is False
assert r["checks"]["cost_recorded"] is False
print("ok")
PY
then
  ok "failed unmeasured record is not a good run"
else
  bad "failed unmeasured record is not a good run"
  cat "$work/out" "$work/err" || true
fi

# Streak over a mixed directory
mkdir -p "$work/runs"
cp tests/run-records/pass-pr-opened.json "$work/runs/gha-90000000001-1.json"
cp tests/run-records/pass-failed-no-pr.json "$work/runs/gha-90000000002-1.json"
run --runs-dir "$work/runs" --streak 10 --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["streak"]
assert s["runs"] == 2
assert s["good"] == 1
assert s["current_streak"] == 0  # latest fixture ended later and failed
assert s["streak_met"] is False
print("ok")
PY
then
  ok "streak resets after a failed latest run"
else
  bad "streak resets after a failed latest run"
  cat "$work/out" "$work/err" || true
fi

# Markdown output does not include session text
run --session "$fix/session-narration-spec.json" --role spec --out-md "$work/q.md" --out-json "$work/q.json"
if [ "$(cat "$work/rc")" -eq 0 ] && grep -q "Run quality (session)" "$work/q.md" \
  && ! grep -q "I'll start by planning" "$work/q.md" \
  && ! grep -q "I'll start by planning" "$work/q.json"; then
  ok "quality report omits session transcript text"
else
  bad "quality report omits session transcript text"
  cat "$work/q.md" "$work/err" || true
fi

# Harness scripts invoke the scorer after meter end
if grep -q 'opencode-run-quality.py' scripts/opencode-agent-run.sh \
  && grep -q 'opencode-run-quality.py' scripts/opencode-agent-fix.sh \
  && grep -q 'opencode-run-quality.py' scripts/opencode-spec-run.sh; then
  ok "spec/build/fix harness scripts write run quality after the worker"
else
  bad "harness scripts missing opencode-run-quality.py"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]
