#!/usr/bin/env bash
# Offline tests for scripts/factory-classify-failure.py (#92, #150): every error_class and input edge case.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
unset OC_RECORD_DIR || true
passed=0
failed=0
cls() { python3 "$root/scripts/factory-classify-failure.py" "$@"; }

ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); cat "$work/last.out" 2>/dev/null || true; }

run_expect() {
  local label="$1" want="$2"
  shift 2
  set +e
  cls "$@" >"$work/last.out" 2>&1
  local rc=$?
  set -e
  local got
  got="$(tr -d '\r' <"$work/last.out" | head -1)"
  if [ "$rc" -eq 0 ] && [ "$got" = "$want" ]; then
    ok "$label"
  else
    bad "$label (rc=$rc got='$got' want='$want')"
  fi
}

# --- missing, empty, binary logs ---
run_expect "missing log file -> other" "error_class=other" --log "$work/does-not-exist.log"
: >"$work/empty.log"
run_expect "empty log -> other" "error_class=other" --log "$work/empty.log"
# Replacement chars only — must not match tool patterns or raise traceback.
printf '\xff\xfe\x00\xff\xfe\x00\n\n' >"$work/binary.log"
run_expect "binary/non-UTF-8 log decodes without traceback" "error_class=other" --log "$work/binary.log"

# --- tool_or_reasoning_format threshold (3+ matching lines) ---
printf 'ok\nSchemaError(a)\nSchemaError(b)\n' >"$work/two-hits.log"
run_expect "two tool-error lines -> other" "error_class=other" --log "$work/two-hits.log"
printf 'SchemaError\nAI_NoSuchToolError\ninvalid tool call\n' >"$work/three-hits.log"
run_expect "three tool-error lines -> tool_or_reasoning_format" "error_class=tool_or_reasoning_format" --log "$work/three-hits.log"
printf 'schemAerror\nschemAerror\nschemAerror\n' >"$work/case-insensitive.log"
run_expect "case-insensitive patterns count" "error_class=tool_or_reasoning_format" --log "$work/case-insensitive.log"

# --- agent-failure-reason wins over log heuristics ---
mkdir -p "$work/reason-dir"
printf 'SchemaError\nSchemaError\nSchemaError\n' >"$work/reason-dir/opencode.log"
printf 'empty_instruction\n' >"$work/reason-dir/agent-failure-reason.txt"
run_expect "agent reason empty_instruction beats tool log" "error_class=empty_instruction" --log "$work/reason-dir/opencode.log"
printf 'not_a_known_reason\n' >"$work/reason-dir/agent-failure-reason.txt"
run_expect "unknown agent reason ignored -> tool class from log" "error_class=tool_or_reasoning_format" --log "$work/reason-dir/opencode.log"

# --- --github-output ---
: >"$work/out.gh"
run_expect "github-output append" "error_class=other" --log "$work/empty.log" --github-output "$work/out.gh"
if [ "$(cat "$work/out.gh")" = "error_class=other" ]; then
  ok "github-output file content"
else
  bad "github-output file content"
fi

# --- argparse: no unhandled traceback ---
set +e
cls >"$work/last.out" 2>&1
rc=$?
set -e
if [ "$rc" -ne 0 ] && ! grep -q 'Traceback' "$work/last.out"; then
  ok "missing --log: argparse exit without traceback"
else
  bad "missing --log (rc=$rc)"
fi

# --- operational log hints stay other (not expanded classes in classifier) ---
cat >"$work/path-policy.log" <<'LOG'
opencode-artifact-scan: path policy block
protected script edit refused
LOG
run_expect "path-policy log lines -> other" "error_class=other" --log "$work/path-policy.log"
cat >"$work/budget.log" <<'LOG'
factory-run-start: issue budget cap exceeded
Cost cap hit
LOG
run_expect "budget cap log -> other" "error_class=other" --log "$work/budget.log"
cat >"$work/verify.log" <<'LOG'
Verification
Result: FAIL
LOG
run_expect "verification fail log -> other" "error_class=other" --log "$work/verify.log"
mkdir -p "$work/vfail-dir"
printf 'Result: FAIL\n' >"$work/vfail-dir/opencode.log"
printf 'verification_failed\n' >"$work/vfail-dir/agent-failure-reason.txt"
run_expect "agent reason verification_failed" "error_class=verification_failed" --log "$work/vfail-dir/opencode.log"

# --- repetition loop: finish=length / high output tokens and zero edits ---
cat >"$work/repeat.log" <<'LOG'
Let me make the edits. First the _run_schedule_like function. Let me also check the docstring of the test.
Let me make the edits. First the _run_schedule_like function. Let me also check the docstring of the test.
finish=length
Output tokens: 32209
agent-run: no changes produced
LOG
run_expect "finish=length + high output + no edits -> repetition_loop" "error_class=repetition_loop" --log "$work/repeat.log"
mkdir -p "$work/repeat-reason"
printf 'finish=length\n' >"$work/repeat-reason/opencode.log"
printf 'repetition_loop\n' >"$work/repeat-reason/agent-failure-reason.txt"
run_expect "agent reason repetition_loop wins" "error_class=repetition_loop" --log "$work/repeat-reason/opencode.log"
cat >"$work/repeat-with-edit.log" <<'LOG'
finish=length
Output tokens: 9000
tool edit filePath tests/test_free_ingest.py
LOG
run_expect "length limit after an edit is not repetition_loop" "error_class=other" --log "$work/repeat-with-edit.log"

# --- session JSON exports (#363): --format default logs omit finish=length and token counts ---
mkdir -p "$work/session-loop/usage" "$work/session-ok/usage"
: >"$work/session-loop/opencode.log"
: >"$work/session-ok/opencode.log"
python3 - "$work/session-loop/usage/session-1.json" "$work/session-ok/usage/session-1.json" <<'PY'
import json, sys

def dump(path, finish, output, tool):
    parts = [{"type": "text", "text": "planning"}]
    if tool:
        parts.append({"type": "tool", "tool": tool, "state": {"status": "completed"}})
    parts.append({"type": "step-finish", "reason": finish, "tokens": {"output": output}})
    json.dump({
        "info": {"id": "ses_test", "tokens": {"output": output}},
        "messages": [{
            "info": {"role": "assistant", "finish": finish, "tokens": {"output": output}},
            "parts": parts,
        }],
    }, open(path, "w", encoding="utf-8"))

dump(sys.argv[1], "length", 8192, None)
dump(sys.argv[2], "stop", 120, "edit")
PY
run_expect "session JSON finish=length + 8192 output + zero edits -> repetition_loop" \
  "error_class=repetition_loop" --log "$work/session-loop/opencode.log" --session-dir "$work/session-loop/usage"
run_expect "session JSON finish=stop + edit tool is not repetition_loop" \
  "error_class=other" --log "$work/session-ok/opencode.log" --session-dir "$work/session-ok/usage"
# Sibling usage/ next to --log, no --session-dir flag.
run_expect "session JSON sibling usage/ dir is discovered from --log" \
  "error_class=repetition_loop" --log "$work/session-loop/opencode.log"
# High output tokens without finish=length still counts when no edit tools ran.
python3 - "$work/session-loop/usage/session-1.json" <<'PY'
import json, sys
json.dump({
    "info": {"id": "ses_high", "tokens": {"output": 9000}},
    "messages": [{
        "info": {"role": "assistant", "finish": "stop", "tokens": {"output": 9000}},
        "parts": [{"type": "step-finish", "reason": "stop", "tokens": {"output": 9000}}],
    }],
}, open(sys.argv[1], "w", encoding="utf-8"))
PY
run_expect "session JSON tokens.output>=8000 + zero edits -> repetition_loop" \
  "error_class=repetition_loop" --log "$work/session-loop/opencode.log" --session-dir "$work/session-loop/usage"
# K-suffixed output token strings in the log still count (usage-metrics abbreviates).
cat >"$work/k-suffix.log" <<'LOG'
Output tokens: 8.4K
agent-run: no changes produced
LOG
run_expect "K-suffixed output tokens + no edits -> repetition_loop" \
  "error_class=repetition_loop" --log "$work/k-suffix.log"

echo
echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]
