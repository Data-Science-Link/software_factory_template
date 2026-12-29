#!/usr/bin/env bash
# Harness verification repair helpers (#363): one automatic OpenCode retry after a failed
# Verification run, mirroring the spec-lint repair in scripts/opencode-spec-run.sh.
set -euo pipefail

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

write_verification_failure_note() {
  local evidence="$1" dest="$2"
  {
    echo "**Harness verification failed** (no PR opened). One automatic repair was attempted or skipped for lack of job time."
    echo ""
    echo '```text'
    verification_failure_excerpt "$evidence"
    echo '```'
  } >"$dest"
}

persist_verify_repair_attempts() {
  local attempts="$1"
  local start_json="${OC_ARTIFACT_DIR:-}/run-start.json"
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
  local meta="${OC_ARTIFACT_DIR}/context-meta.txt"
  if [ -f "$meta" ] && ! grep -qx "verify_repair_attempts=$attempts" "$meta" 2>/dev/null; then
    printf 'verify_repair_attempts=%s\n' "$attempts" >>"$meta"
  fi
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