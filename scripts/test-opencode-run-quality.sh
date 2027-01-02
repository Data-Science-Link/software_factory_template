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

unset GITHUB_RUN_ATTEMPT || true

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
assert s["checks"]["output_within_budget"] is True
assert s["checks"]["cache_hit"] is True
assert s["checks"]["no_loops"] is True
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
assert s["checks"]["no_loops"] is False
assert s["tool_calls"] == 0
print("ok")
PY
then
  ok "narration-only spec session fails no_loops (#358 shape)"
else
  bad "narration-only spec session fails no_loops"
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

# Step cap alone does not fail no_loops (within_step_cap is separate)
run --session "$fix/session-at-step-cap.json" --role spec --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["no_loops"] is True, s
assert s["checks"]["within_step_cap"] is False, s
print("ok")
PY
then
  ok "step-cap spec session fails within_step_cap only, not no_loops"
else
  bad "step-cap spec session fails within_step_cap only, not no_loops"
  cat "$work/out" "$work/err" || true
fi

# Distinct tool args in OpenCode export shape (state.input) are not a loop
run --session "$fix/session-three-distinct-edits.json" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["no_loops"] is True, s
print("ok")
PY
then
  ok "three distinct edits (state.input) pass no_loops"
else
  bad "three distinct edits (state.input) pass no_loops"
  cat "$work/out" "$work/err" || true
fi

# Redacted exports: identical input_hash still fails no_loops
run --session "$fix/session-redacted-same-hash.json" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["no_loops"] is False, s
print("ok")
PY
then
  ok "redacted export: three identical input_hash fails no_loops"
else
  bad "redacted export: three identical input_hash fails no_loops"
  cat "$work/out" "$work/err" || true
fi

run --session "$fix/session-redacted-distinct-hash.json" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["no_loops"] is True, s
print("ok")
PY
then
  ok "redacted export: distinct input_hash passes no_loops"
else
  bad "redacted export: distinct input_hash passes no_loops"
  cat "$work/out" "$work/err" || true
fi

# Repeated identical tool calls fail no_loops
run --session "$fix/session-repeat-read.json" --role spec --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["no_loops"] is False, s
print("ok")
PY
then
  ok "repeated identical reads fail no_loops"
else
  bad "repeated identical reads fail no_loops"
  cat "$work/out" "$work/err" || true
fi

# spec_repair_attempts fails zero_retries
mkdir -p "$work/specrec/usage"
echo '{"spec_repair_attempts": 1}' >"$work/specrec/run-start.json"
cp "$fix/session-good-spec.json" "$work/specrec/usage/session-1.json"
OC_RECORD_DIR="$work/specrec" "$py" "$score" --session-dir "$work/specrec/usage" --role spec --json >"$work/specrepair.json"
if "$py" - "$work/specrepair.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["zero_retries"] is False, s
print("ok")
PY
then
  ok "zero_retries fails when spec_repair_attempts=1"
else
  bad "zero_retries fails when spec_repair_attempts=1"
  cat "$work/specrepair.json" || true
fi

# Single continued session: breakdown labels initial vs repair after lint repair prompt
mkdir -p "$work/specsplit/usage"
"$py" - "$fix/session-good-spec.json" "$work/specsplit/usage/session-1.json" <<'PY'
import copy, json, sys

src = json.load(open(sys.argv[1], encoding="utf-8"))
repair_user = {
    "info": {"role": "user"},
    "parts": [{"type": "text", "text": (
        "The previous spec draft failed harness lint/checks. Output one corrected spec only."
    )}],
}
repair_asst = {
    "info": {"role": "assistant"},
    "parts": [
        {"type": "tool", "tool": "read", "state": {"status": "completed", "input": {"filePath": "x"}}},
        {"type": "text", "text": "corrected spec"},
    ],
}
src["messages"] = list(src.get("messages") or []) + [repair_user, repair_asst]
json.dump(src, open(sys.argv[2], "w", encoding="utf-8"), indent=2)
PY
echo '{"spec_repair_attempts": 1}' >"$work/specsplit/run-start.json"
OC_RECORD_DIR="$work/specsplit" "$py" "$score" --session-dir "$work/specsplit/usage" --role spec --json >"$work/specsplit.json"
if "$py" - "$work/specsplit.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
bd = s.get("session_breakdown") or []
assert len(bd) == 2 and bd[0]["label"] == "initial" and bd[1]["label"] == "repair", bd
assert bd[1]["tool_calls"] >= 1, bd
print("ok")
PY
then
  ok "single-session spec repair splits breakdown initial/repair"
else
  bad "single-session spec repair splits breakdown initial/repair"
  cat "$work/specsplit.json" || true
fi

# Multi-session cost_usd is summed
mkdir -p "$work/multi/usage"
cp "$fix/session-multi-a.json" "$work/multi/usage/session-1.json"
cp "$fix/session-multi-b.json" "$work/multi/usage/session-2.json"
"$py" "$score" --session-dir "$work/multi/usage" --role spec --json >"$work/multi.json"
if "$py" - "$work/multi.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert abs(float(s["cost_usd"]) - 0.08) < 1e-6, s
assert s.get("sessions") == 2
print("ok")
PY
then
  ok "aggregate cost_usd sums sessions"
else
  bad "aggregate cost_usd sums sessions"
  cat "$work/multi.json" || true
fi

# Repetition-loop session fails no_loops
run --session "$fix/session-loop-build.json" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["session_good"] is False, s
assert s["checks"]["no_loops"] is False
print("ok")
PY
then
  ok "repetition-loop build session fails no_loops"
else
  bad "repetition-loop build session fails no_loops"
  cat "$work/out" "$work/err" || true
fi

# Passing scorecard record is a good run
run --record "$fix/record-good-build.json" --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["record"]
assert r["good"] is True, r
assert r["checks"]["pass_at_1"] is True
assert r["checks"]["gate_passed"] is True
assert r["checks"]["within_issue_target"] is True
assert r["checks"]["within_predicted_cost"] is True
assert r["checks"]["output_within_budget"] is True
assert r["checks"]["within_job_time"] is True
print("ok")
PY
then
  ok "record-good-build is a good run"
else
  bad "record-good-build is a good run"
  cat "$work/out" "$work/err" || true
fi

# High tokens/duration stay diagnostic; PR gates + cost still make a clean run (#397)
run --record tests/run-records/pass-pr-opened.json --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
r = json.load(open(sys.argv[1]))["record"]
assert r["good"] is True, r
assert r["checks"]["output_within_budget"] is False
assert r["checks"]["within_job_time"] is False
assert r["checks"]["within_predicted_cost"] is True
print("ok")
PY
then
  ok "pass-pr-opened is clean with low tokens/job-time diagnostics"
else
  bad "pass-pr-opened is clean with low tokens/job-time diagnostics"
  cat "$work/out" "$work/err" || true
fi

# verify_repair does not break session clean when gates would pass
mkdir -p "$work/vrep/usage"
echo '{"verify_repair_attempts": 1}' >"$work/vrep/run-start.json"
cp "$fix/session-good-build.json" "$work/vrep/usage/session-1.json"
OC_RECORD_DIR="$work/vrep" "$py" "$score" --session-dir "$work/vrep/usage" --role build --json >"$work/vrep.json"
if "$py" - "$work/vrep.json" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["zero_retries"] is False, s
assert s["session_good"] is True, s
print("ok")
PY
then
  ok "verify_repair is diagnostic only for session clean"
else
  bad "verify_repair is diagnostic only for session clean"
  cat "$work/vrep.json" || true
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

# Surgical diff within spec Files
run --session "$fix/session-good-build.json" --role build \
  --spec "$fix/spec-files.md" --patch "$fix/patch-surgical.diff" --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["surgical_diff"] is True, s
assert s["session_good"] is True, s
print("ok")
PY
then
  ok "surgical patch stays inside spec Files"
else
  bad "surgical patch stays inside spec Files"
  cat "$work/out" "$work/err" || true
fi

# Harness-staged factory/specs/issue-N.md is allowed (same as factory-file-scope.py)
run --session "$fix/session-good-build.json" --role build \
  --spec "$fix/spec-files.md" --patch "$fix/patch-harness-spec.diff" --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["surgical_diff"] is True, s
print("ok")
PY
then
  ok "patch including factory/specs/issue-N.md passes surgical_diff"
else
  bad "patch including factory/specs/issue-N.md passes surgical_diff"
  cat "$work/out" "$work/err" || true
fi

# Extra path outside spec Files fails surgical_diff
run --session "$fix/session-good-build.json" --role build \
  --spec "$fix/spec-files.md" --patch "$fix/patch-extra.diff" --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["checks"]["surgical_diff"] is False, s
assert s["session_good"] is False, s
print("ok")
PY
then
  ok "patch outside spec Files fails surgical_diff"
else
  bad "patch outside spec Files fails surgical_diff"
  cat "$work/out" "$work/err" || true
fi

# Multi-session exports: filename order is reverse-chronological; scorer must aggregate
mkdir -p "$work/multi/usage"
"$py" - "$fix/session-good-build.json" "$work/multi/usage/session-1.json" "$work/multi/usage/session-2.json" <<'PY'
import copy, json, sys

src = json.load(open(sys.argv[1], encoding="utf-8"))
repair = copy.deepcopy(src)
repair["info"]["id"] = "ses_repair"
repair["info"]["tokens"]["output"] = 900
repair["info"]["tokens"]["reasoning"] = 600
repair.setdefault("info", {}).setdefault("time", {})["created"] = 2_000_000
repair["info"]["time"]["updated"] = 2_001_000

initial = copy.deepcopy(src)
initial["info"]["id"] = "ses_initial"
initial["info"]["tokens"]["output"] = 400
initial["info"]["tokens"]["reasoning"] = 200
initial.setdefault("info", {}).setdefault("time", {})["created"] = 1_000_000
initial["info"]["time"]["updated"] = 1_000_500

# Harness writes session-1.json = repair (newer), session-2.json = initial (older)
json.dump(repair, open(sys.argv[2], "w", encoding="utf-8"), indent=2)
json.dump(initial, open(sys.argv[3], "w", encoding="utf-8"), indent=2)
PY

run --session-dir "$work/multi/usage" --role build --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["sessions"] == 2, s
assert s["assistant_turns"] == 2, s
assert s["tool_calls"] == 4, s
assert s["tokens_out"] == 2100, s  # (400+200) + (900+600) billed
bd = s.get("session_breakdown") or []
assert len(bd) == 2 and bd[0]["label"] == "initial" and bd[1]["label"] == "repair", bd
assert bd[0]["tokens_out"] == 600 and bd[1]["tokens_out"] == 1500, bd
print("ok")
PY
then
  ok "multi-session score aggregates chronological exports"
else
  bad "multi-session score aggregates chronological exports"
  cat "$work/out" "$work/err" || true
fi

# Default session dir is $OC_RECORD_DIR/usage
mkdir -p "$work/record/usage"
cp "$fix/session-good-build.json" "$work/record/usage/session-1.json"
set +e
OC_RECORD_DIR="$work/record" "$py" "$score" --role build --json >"$work/out" 2>"$work/err"
rc=$?
set -e
if [ "$rc" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))["session"]
assert s["session_good"] is True, s
print("ok")
PY
then
  ok "scores sessions from \$OC_RECORD_DIR/usage"
else
  bad "scores sessions from \$OC_RECORD_DIR/usage"
  cat "$work/out" "$work/err" || true
fi

# Production line metrics from fixture run records
mkdir -p "$work/prod"
cp "$fix/production-runs/"*.json "$work/prod/"
run --runs-dir "$work/prod" --rolling-window 20 --as-of 2027-01-02T00:00:00Z --json
if [ "$(cat "$work/rc")" -eq 0 ] && "$py" - "$work/out" <<'PY'
import json, sys
p = json.load(open(sys.argv[1]))["production_line"]
assert p["rolling_build_runs"] == 5
assert p["mergeable_pr_count"] == 4
assert abs(p["mergeable_pr_rate"] - 0.8) < 1e-9
assert p["mergeable_pr_target_met"] is True
assert p["merged_issue_count"] == 4
assert abs(p["median_cost_merged_issue_usd"] - 0.07) < 1e-9
assert p["median_cost_target_met"] is True
assert p["stay_merged_cohort_count"] == 3
assert p["stay_merged_count"] == 2
assert abs(p["stay_merged_rate"] - (2 / 3)) < 1e-9
assert "current_streak" in p  # legacy JSON only
print("ok")
PY
then
  ok "production_line metrics from fixture run records"
else
  bad "production_line metrics from fixture run records"
  cat "$work/out" "$work/err" || true
fi

run --runs-dir "$work/prod" --json --out-md "$work/pl.md"
if [ "$(cat "$work/rc")" -eq 0 ] && grep -q "Production line (run records)" "$work/pl.md" \
  && ! grep -qi "streak target" "$work/pl.md"; then
  ok "production_line markdown omits streak language"
else
  bad "production_line markdown omits streak language"
  cat "$work/pl.md" "$work/err" || true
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

# Harness scripts invoke the scorer after meter end, from the template script dir
if grep -q 'opencode-run-quality.py' scripts/opencode-agent-run.sh \
  && grep -q 'opencode-run-quality.py' scripts/opencode-agent-fix.sh \
  && grep -q 'opencode-run-quality.py' scripts/opencode-spec-run.sh \
  && grep -q 'OC_RECORD_DIR' scripts/opencode-agent-run.sh \
  && grep -q 'quality_dir="$record_dir/usage"' scripts/opencode-agent-run.sh \
  && grep -q 'quality_dir="$record_dir/usage"' scripts/opencode-spec-run.sh \
  && grep -q 'quality_dir="$record_dir/usage"' scripts/opencode-agent-fix.sh \
  && grep -q '"$here/opencode-run-quality.py"' scripts/opencode-agent-run.sh \
  && grep -q '"$here/opencode-run-quality.py"' scripts/opencode-spec-run.sh \
  && grep -q '"$trusted/scripts/opencode-run-quality.py"' scripts/opencode-agent-fix.sh; then
  ok "spec/build/fix harness scripts write run quality from \$OC_RECORD_DIR/usage"
else
  bad "harness scripts missing opencode-run-quality.py session-dir wiring"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]
