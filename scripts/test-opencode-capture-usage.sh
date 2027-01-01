#!/usr/bin/env bash
# CI-friendly tests for scripts/opencode-capture-usage.sh (sanitized export fixtures).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
capture="$root/scripts/opencode-capture-usage.sh"
fixtures="$root/tests/factory-usage"
both="$fixtures/opencode-export-session-1.json:$fixtures/opencode-export-session-2.json"

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

run_case() {
  local name=$1 fixture=$2
  shift 2
  local out
  out="$tmpdir/case-${name//[^A-Za-z0-9._-]/_}.out"
  OPENCODE_USAGE_FIXTURE="$fixture" bash "$capture" "$out"
  for needle in "$@"; do
    if ! grep -Fq "$needle" "$out"; then
      echo "FAIL $name: missing expected line: $needle" >&2
      cat "$out" >&2
      rm -f "$out"
      exit 1
    fi
  done
  rm -f "$out"
  echo "PASS  $name"
}

run_case_no_cost_var() {
  local name=$1 fixture=$2
  local combined
  combined="$tmpdir/combined-${name//[^A-Za-z0-9._-]/_}.out"
  if OPENCODE_USAGE_FIXTURE="$fixture" bash "$capture" 2>/dev/null | tee "$combined" | grep -q '^OC_OPENCODE_COST='; then
    echo "FAIL $name: expected no OC_OPENCODE_COST line" >&2
    cat "$combined" >&2
    rm -f "$combined"
    exit 1
  fi
  rm -f "$combined"
  echo "PASS  $name (no OC_OPENCODE_COST)"
}

run_case "export-sessions" "$both" \
  "Input tokens: 2.0K" \
  "Output tokens: 240" \
  "Cache read: 8.0K" \
  "OpenCode-reported cost: \$0.00164" \
  "Model: deepinfra/Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo" \
  "opencode export"

run_case "single-session" "$fixtures/opencode-export-session-1.json" \
  "Model: deepinfra/Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo"

empty_out="$tmpdir/empty.out"
OPENCODE_USAGE_FIXTURE="" OC_USAGE_SESSION_DIR="$tmpdir/no-sessions" bash "$capture" "$empty_out" >/dev/null
if grep -q 'Input tokens:' "$empty_out"; then
  echo "FAIL empty: should not report input tokens" >&2
  cat "$empty_out" >&2
  exit 1
fi
if ! grep -Fq 'not available' "$empty_out"; then
  echo "FAIL empty: expected not available message" >&2
  exit 1
fi
rm -f "$empty_out"
echo "PASS  empty-output"

no_cost_fixture="$tmpdir/no-cost.json"
python3 - "$fixtures/opencode-export-session-1.json" "$no_cost_fixture" <<'PY'
import json, sys
src, dst = sys.argv[1], sys.argv[2]
data = json.load(open(src, encoding="utf-8"))
for msg in data.get("messages") or []:
    info = msg.get("info") if isinstance(msg, dict) else None
    if isinstance(info, dict) and info.get("role") == "assistant":
        info["cost"] = None
json.dump(data, open(dst, "w"), indent=2)
PY
run_case "no-cost" "$no_cost_fixture" \
  "OpenCode-reported cost: not measured"
run_case_no_cost_var "no-cost" "$no_cost_fixture"

missing_out="$tmpdir/missing-fixture.out"
if OPENCODE_USAGE_FIXTURE="/no/such/export.json" bash "$capture" "$missing_out" >/dev/null \
  && grep -Fq 'not available' "$missing_out"; then
  echo "PASS  missing-fixture-file"
  rm -f "$missing_out"
else
  echo "FAIL missing-fixture-file" >&2
  exit 1
fi

echo "All opencode capture usage tests passed."