#!/usr/bin/env bash
# Plain-markdown token usage from sanitized opencode session exports (scripts/factory-usage.py).
set -euo pipefail
out="${1:-}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rec="${OC_RECORD_DIR:-${OC_ARTIFACT_DIR:-}-record}"
session_dir="${OC_USAGE_SESSION_DIR:-$rec/usage}"
shopt -s nullglob
paths=()
if [ -n "${OPENCODE_USAGE_FIXTURE:-}" ]; then IFS=: read -ra paths <<<"$OPENCODE_USAGE_FIXTURE"; fi
if [ ${#paths[@]} -eq 0 ]; then paths=("$session_dir"/session-*.json); fi
NA=$'## Token usage (opencode export)\n\n(not available — no sanitized session exports in the run record yet)'
if [ ${#paths[@]} -eq 0 ] || ! combined="$(python3 "$here/factory-usage.py" --markdown "${paths[@]}" 2>/dev/null)"; then
  body="$NA"
else
  body="$(printf '%s\n' "$combined" | sed '/^OC_OPENCODE_COST=/d')"
  cost_var="$(printf '%s\n' "$combined" | grep '^OC_OPENCODE_COST=' || true)"
fi
[ -n "$out" ] && printf '%s\n' "$body" >"$out"
printf '%s\n' "$body"
if [ -n "${cost_var:-}" ]; then printf '%s\n' "$cost_var"; fi