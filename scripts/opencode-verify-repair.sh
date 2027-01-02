#!/usr/bin/env bash
# Harness verification repair helpers (#363, #400): one automatic OpenCode retry after a failed
# Verification run, continuing the same OpenCode session (--session) like spec-lint repair.
set -euo pipefail

verify_repair_scripts_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# opencode run --format json; optional --session for repair turns (reuses context/cache).
verify_repair_run_opencode() {
  local agent_name="$1" model_id="$2" session_for_run="${3:-}" message="$4" jsonl_path="$5" log_path="$6" timeout_s="$7"
  local extra_session=()
  if [ -n "$session_for_run" ]; then extra_session=(--session "$session_for_run"); fi
  timeout -k 15 "$timeout_s" opencode run --pure --format json "${extra_session[@]}" \
    --agent "$agent_name" --model "deepinfra/${model_id}" -- "$message" >>"$jsonl_path" 2>>"$log_path"
}

verify_repair_session_id_from_jsonl() {
  python3 "$verify_repair_scripts_dir/opencode-run-jsonl.py" session-id "$1" 2>/dev/null || true
}

verify_repair_append_jsonl_to_log() {
  python3 "$verify_repair_scripts_dir/opencode-run-jsonl.py" append-log "$1" "$2" 2>/dev/null || true
}

VERIFY_EXCERPT_MAX="${OC_VERIFY_EXCERPT_MAX:-4096}"
VERIFY_REPAIR_RESERVE="${OC_VERIFY_REPAIR_RESERVE_SECONDS:-180}"

evidence_passed() {
  local f="$1"
  [ -f "$f" ] && grep -qE '^Result: PASS' "$f"
}

evidence_failed() {
  local f="$1"
  [ -f "$f" ] && grep -qE '^Result: FAIL' "$f"
}

verification_skipped() {
  local f="$1"
  [ -f "$f" ] && grep -q 'Verification run by the harness: not run (' "$f"
}

verification_unacceptable_after_repair() {
  local f="$1" attempts="$2"
  if [ "$attempts" -ge 1 ]; then
    evidence_passed "$f" || return 0
    return 1
  fi
  evidence_failed "$f"
}

# Print a trimmed failure summary for the repair prompt (no secrets; cap ~4K).
verification_failure_excerpt() {
  local evidence="$1"
  python3 - "$evidence" "$VERIFY_EXCERPT_MAX" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
cap = int(sys.argv[2])
try:
    text = path.read_text(encoding="utf-8", errors="replace")
except OSError:
    print("(could not read verification evidence)")
    raise SystemExit(0)
lines = text.splitlines()
out = []
for ln in lines:
    if ln.startswith("Result:") or ln.startswith("  FAILED "):
        out.append(ln)
marker = "--- output ---"
if marker in text:
    tail = text.split(marker, 1)[1].strip()
    if tail:
        out.append("")
        out.append("--- harness command output (trimmed) ---")
        out.append(tail[-cap:])
else:
    out.extend(lines[-40:])
body = "\n".join(out).strip()
if len(body) > cap:
    body = body[-cap:]
print(body or "(no failure detail in evidence)")
PY
}

# Seconds left in the agent job budget for a repair + re-verify round.
verify_repair_budget_ok() {
  local budget_cap="${OC_AGENT_BUDGET_SECONDS:-720}"
  local need="$VERIFY_REPAIR_RESERVE"
  local left=$(( budget_cap - SECONDS ))
  [ "$left" -ge "$need" ]
}

# Shared repair rules (build + fix prompts).
verify_repair_rules_prose() {
  cat <<'EOF'
Harness verification failed after your session. Fix product code so the harness Verification
commands pass. You may only correct tests that THIS run added or changed in the first worker
session; do not delete, skip, mark xfail, or loosen assertions in pre-existing tests. Keep
the spec's acceptance criteria.

Do not edit the approved spec, its Verification section, or harness scripts.
This is the only automatic repair attempt.
EOF
}

verify_repair_prompt_suffix() {
  local excerpt="$1"
  verify_repair_rules_prose
  echo ""
  echo "Verification failure (trimmed):"
  echo "$excerpt"
}

# Issue + per-run spend: prior + spent so far + estimate must stay within caps (conservative).
verify_repair_cost_ok() {
  local usage_metrics="${1:-}"
  python3 - "$usage_metrics" <<'PY'
import json, os, re, sys
from pathlib import Path

usage_path = Path(sys.argv[1]) if sys.argv[1] else None
art = os.environ.get("OC_ARTIFACT_DIR", "")
rec = os.environ.get("OC_RECORD_DIR", "")
start_path = None
for p in (Path(art) / "run-start.json" if art else None,
          Path(rec) / "run-start.json" if rec else None):
    if p and p.is_file():
        start_path = p
        break
if not start_path:
    raise SystemExit(0)  # no budget data; allow repair (job time check still applies)

try:
    start = json.loads(start_path.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(0)

prior = float(start.get("prior_spend_usd") or 0)
cap = float(start.get("cap_usd") or 1.0)
predicted = float(start.get("predicted_cost_usd") or 0)
run_cap = predicted * 2 if predicted > 0 else cap

def parse_cost_usd(text: str) -> float | None:
    m = re.search(r"OpenCode-reported cost:\s*\$([0-9]+(?:\.[0-9]+)?)", text)
    if m:
        return float(m.group(1))
    m = re.search(r"Cost:\s*\$([0-9]+(?:\.[0-9]+)?)", text)
    return float(m.group(1)) if m else None

spent = 0.0
if usage_path and usage_path.is_file():
    spent = parse_cost_usd(usage_path.read_text(encoding="utf-8", errors="replace")) or 0.0
ks = Path(rec) / "key-spend.json" if rec else None
if ks and ks.is_file():
    try:
        kd = json.loads(ks.read_text(encoding="utf-8"))
        spent = max(spent, float(kd.get("end_usd", 0)) - float(kd.get("start_usd", 0)))
    except Exception:
        pass
estimate = spent if spent > 0 else (predicted if predicted > 0 else 0.05)

if prior + spent + estimate > cap + 1e-9:
    print(f"verify-repair: skip repair (issue cap): prior ${prior:.4f} + spent ${spent:.4f} + estimate ${estimate:.4f} > cap ${cap:.2f}", file=sys.stderr)
    raise SystemExit(1)
if spent + estimate > run_cap + 1e-9:
    print(f"verify-repair: skip repair (run cap): spent ${spent:.4f} + estimate ${estimate:.4f} > run cap ${run_cap:.4f}", file=sys.stderr)
    raise SystemExit(1)
raise SystemExit(0)
PY
}

# Halve factory-build / factory-fix step caps for the repair session (OpenCode config merge).
verify_repair_export_half_step_config() {
  local cfg="${OPENCODE_CONFIG:-}"
  [ -f "$cfg" ] || return 0
  OC_VERIFY_REPAIR_CONFIG_CONTENT="$(python3 - "$cfg" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
for name in ("factory-build", "factory-fix"):
    agent = (cfg.get("agent") or {}).get(name)
    if isinstance(agent, dict) and isinstance(agent.get("steps"), int):
        agent["steps"] = max(1, agent["steps"] // 2)
print(json.dumps(cfg))
PY
)"
  export OC_VERIFY_REPAIR_CONFIG_CONTENT
}

verify_repair_with_half_step_config() {
  local _saved="${OPENCODE_CONFIG_CONTENT:-}"
  verify_repair_export_half_step_config
  if [ -n "${OC_VERIFY_REPAIR_CONFIG_CONTENT:-}" ]; then
    export OPENCODE_CONFIG_CONTENT="$OC_VERIFY_REPAIR_CONFIG_CONTENT"
  fi
  "$@"
  local rc=$?
  if [ -n "$_saved" ]; then export OPENCODE_CONFIG_CONTENT="$_saved"
  else unset OPENCODE_CONFIG_CONTENT; fi
  return "$rc"
}

verify_repair_test_patch_ok() {
  local base_ref="$1" first_patch="$2" final_patch="$3"
  local guard="${VERIFY_REPAIR_TEST_GUARD:-}"
  [ -n "$guard" ] && [ -f "$guard" ] || guard="$(dirname "${BASH_SOURCE[0]}")/verify-repair-test-guard.py"
  python3 "$guard" --repo . --base-ref "$base_ref" --first-patch "$first_patch" --final-patch "$final_patch"
}

write_verification_failure_note() {
  local evidence="$1" dest="$2" reason="${3:-}"
  {
    echo "**Harness verification failed** (no PR opened). One automatic repair was attempted or skipped for lack of job time."
    [ -n "$reason" ] && echo "" && echo "Reason: ${reason}"
    echo ""
    echo '```text'
    verification_failure_excerpt "$evidence"
    echo '```'
  } >"$dest"
}

persist_verify_repair_attempts() {
  local attempts="$1"
  _merge_verify_repair_into_start_json "${OC_ARTIFACT_DIR:-}/run-start.json" "$attempts"
  local rec="${OC_RECORD_DIR:-}"
  if [ -n "$rec" ]; then
    mkdir -p "$rec"
  fi
  if [ -n "$rec" ] && [ -f "$rec/run-start.json" ]; then
    _merge_verify_repair_into_start_json "$rec/run-start.json" "$attempts"
  elif [ -n "$rec" ] && [ -f "${OC_ARTIFACT_DIR:-}/run-start.json" ]; then
    cp "${OC_ARTIFACT_DIR}/run-start.json" "$rec/run-start.json"
    _merge_verify_repair_into_start_json "$rec/run-start.json" "$attempts"
  fi
  local meta="${OC_ARTIFACT_DIR}/context-meta.txt"
  if [ -f "$meta" ] && ! grep -qx "verify_repair_attempts=$attempts" "$meta" 2>/dev/null; then
    printf 'verify_repair_attempts=%s\n' "$attempts" >>"$meta"
  fi
  meta="${OC_ARTIFACT_DIR}/fix-meta.txt"
  if [ -f "$meta" ] && ! grep -qx "verify_repair_attempts=$attempts" "$meta" 2>/dev/null; then
    printf 'verify_repair_attempts=%s\n' "$attempts" >>"$meta"
  fi
}

_merge_verify_repair_into_start_json() {
  local start_json="$1" attempts="$2"
  [ -f "$start_json" ] || return 0
  python3 - "$start_json" "$attempts" <<'PY' || true
import json, sys
path, attempts = sys.argv[1], int(sys.argv[2])
try:
    data = json.load(open(path, encoding="utf-8"))
except Exception:
    data = {}
data["verify_repair_attempts"] = attempts
json.dump(data, open(path, "w"), indent=2, sort_keys=True)
PY
}

record_agent_wall_seconds() {
  local started="${OC_AGENT_JOB_START_SECONDS:-}"
  [ -n "$started" ] || return 0
  local wall=$((SECONDS - started))
  local rec="${OC_RECORD_DIR:-}"
  [ -n "$rec" ] || return 0
  python3 - "$rec/run-clock.json" "$wall" <<'PY' 2>/dev/null || true
import json, sys
try:
    d = json.load(open(sys.argv[1], encoding="utf-8"))
except Exception:
    d = {}
d["agent_wall_s"] = int(sys.argv[2])
json.dump(d, open(sys.argv[1], "w"), sort_keys=True)
PY
}