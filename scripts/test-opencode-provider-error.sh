#!/usr/bin/env bash
# Offline tests for provider overload classification and backoff (#370).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

log429="$work/429.log"
printf 'HTTP 429: {"error":{"message":"Model busy, retry later","code":"engine_overloaded"}}\n' >"$log429"
if "$py" scripts/opencode-provider-error.py test-log "$log429"; then
  ok "classifies DeepInfra engine_overloaded 429"
else bad "classifies 429"; fi

printf 'ok\n' >"$work/ok.log"
if "$py" scripts/opencode-provider-error.py test-log "$work/ok.log"; then
  bad "benign log must not classify as provider error"
else ok "benign log not provider error"; fi

bo="$("$py" scripts/opencode-provider-error.py backoff 1 "$log429")"
if [ "$bo" -ge 10 ] && [ "$bo" -le 300 ]; then
  ok "backoff schedule returns seconds"
else bad "backoff $bo"; fi

printf 'Retry-After: 45\n' >>"$log429"
bo2="$("$py" scripts/opencode-provider-error.py backoff 1 "$log429")"
if [ "$bo2" = 45 ]; then ok "respects Retry-After header"
else bad "Retry-After (got $bo2)"; fi

draft() { "$py" scripts/opencode-spec-draft.py "$@"; }
ctx="$work/ctx.md"
printf '## Issue #1: t\n\n### Issue body\n\nVerification: the #319 and #269 fixtures.\n' >"$ctx"
printf 'provider noise 429 engine_overloaded\n' >"$work/p.log"
if draft build --log "$work/p.log" --issue 7 --out-dir "$work/out" --context "$ctx" --opencode-exit 1 \
  2>"$work/p.stderr" | grep -q failed \
  && grep -qx 'failure_class=provider_error' "$work/out/spec-meta.txt" \
  && grep -q 'provider busy' "$work/out/spec-comment.md" \
  && ! grep -q 'lint repair' "$work/out/spec-comment.md"; then
  ok "build: provider exit becomes provider_error (not lint)"
else bad "build provider_error"; head -8 "$work/out/spec-comment.md" 2>/dev/null; cat "$work/out/spec-meta.txt" 2>/dev/null; fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]