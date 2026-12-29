#!/usr/bin/env bash
# /oc spec lint repair helpers: budget guard, reduced step cap, session continue.
set -euo pipefail

SPEC_REPAIR_STEPS="${OC_SPEC_REPAIR_STEPS:-4}"

# Skip lint repair when issue spend is already at/above target or caps would be exceeded.
spec_repair_cost_ok() {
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
    raise SystemExit(0)

try:
    start = json.loads(start_path.read_text(encoding="utf-8"))
except Exception:
    raise SystemExit(0)

prior = float(start.get("prior_spend_usd") or 0)
cap = float(start.get("cap_usd") or 1.0)
target = float(start.get("issue_target_usd") or 0.15)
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
estimate = max(0.02, spent * 0.25) if spent > 0 else (predicted * 0.5 if predicted > 0 else 0.03)
issue_spend = prior + spent

if issue_spend >= target - 1e-9:
    print(
        f"spec-repair: skip repair (issue target): prior ${prior:.4f} + spent ${spent:.4f} "
        f">= target ${target:.2f}",
        file=sys.stderr,
    )
    raise SystemExit(1)
if prior + spent + estimate > cap + 1e-9:
    print(
        f"spec-repair: skip repair (issue cap): prior ${prior:.4f} + spent ${spent:.4f} "
        f"+ estimate ${estimate:.4f} > cap ${cap:.2f}",
        file=sys.stderr,
    )
    raise SystemExit(1)
if spent + estimate > run_cap + 1e-9:
    print(
        f"spec-repair: skip repair (run cap): spent ${spent:.4f} + estimate ${estimate:.4f} "
        f"> run cap ${run_cap:.4f}",
        file=sys.stderr,
    )
    raise SystemExit(1)
raise SystemExit(0)
PY
}

spec_repair_export_step_config() {
  local cfg="${OPENCODE_CONFIG:-}"
  local steps="$SPEC_REPAIR_STEPS"
  [ -f "$cfg" ] || return 0
  OC_SPEC_REPAIR_CONFIG_CONTENT="$(python3 - "$cfg" "$steps" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
steps = int(sys.argv[2])
agent = (cfg.get("agent") or {}).get("factory-spec")
if isinstance(agent, dict):
    agent["steps"] = max(1, steps)
print(json.dumps(cfg))
PY
)"
  export OC_SPEC_REPAIR_CONFIG_CONTENT
}

spec_repair_with_step_config() {
  local _saved="${OPENCODE_CONFIG_CONTENT:-}"
  spec_repair_export_step_config
  if [ -n "${OC_SPEC_REPAIR_CONFIG_CONTENT:-}" ]; then
    export OPENCODE_CONFIG_CONTENT="$OC_SPEC_REPAIR_CONFIG_CONTENT"
  fi
  "$@"
  local rc=$?
  if [ -n "$_saved" ]; then export OPENCODE_CONFIG_CONTENT="$_saved"
  else unset OPENCODE_CONFIG_CONTENT; fi
  return "$rc"
}