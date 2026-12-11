#!/usr/bin/env bash
# Offline tests for the factory-cost.sh / deepinfra-cost.sh skip path (#329).
# Picked up by scripts/test-all.sh. Never prints a real key; the sentinel below is fake.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

passed=0
failed=0
SENTINEL="factory-cost-test-not-a-key"

pass() { echo "PASS  $1"; passed=$((passed + 1)); }
fail() { echo "FAIL  $1"; failed=$((failed + 1)); }

# Drop inherited agent/CI context so each case sets only what it means to test.
base_env() {
  env -u DEEPINFRA_API_KEY -u CURSOR_AGENT -u CURSOR_CLOUD_AGENT \
    -u GITHUB_ACTIONS -u CI -u FACTORY_COST_CONTEXT -u FACTORY_COST_UNDER_TEST \
    "$@"
}

# run_case <name> <expect_rc> <expect_stdout> <expect_stderr_substr_or_-> -- <cmd...>
# expect_stdout "-" means "do not check exact stdout".
# A trailing "!" on expect_rc means any other code is a pass (used for the non-skip path).
run_case() {
  local name="$1" expect_rc="$2" expect_out="$3" expect_err="$4"
  shift 4
  [ "$1" = "--" ] || { fail "$name (bad harness)"; return; }
  shift
  local out err rc negate=0
  if [ "$expect_rc" = "!" ]; then
    negate=1
    expect_rc=0
  fi
  out="$(mktemp)"
  err="$(mktemp)"
  set +e
  base_env "$@" >"$out" 2>"$err"
  rc=$?
  set -e
  local ok=1
  if [ "$negate" -eq 1 ]; then
    [ "$rc" -ne 0 ] || ok=0
  else
    [ "$rc" -eq "$expect_rc" ] || ok=0
  fi
  if [ "$expect_out" != "-" ] && [ "$(cat "$out")" != "$expect_out" ]; then
    ok=0
  fi
  if [ "$expect_err" = "-" ]; then
    :
  elif [ -z "$expect_err" ]; then
    [ ! -s "$err" ] || ok=0
  elif ! grep -F -q -- "$expect_err" "$err"; then
    ok=0
  fi
  if grep -F -q -- "$SENTINEL" "$out" || grep -F -q -- "$SENTINEL" "$err"; then
    ok=0
    echo "sentinel appeared in output for: $name" >&2
  fi
  if [ "$ok" -eq 1 ]; then
    pass "$name"
  else
    fail "$name (rc=$rc)"
    echo "--- stdout ---" >&2
    cat "$out" >&2
    echo "--- stderr ---" >&2
    cat "$err" >&2
  fi
  rm -f "$out" "$err"
}

CLOUD="Cost: not measured (Cursor cloud agent)"
ABSENT="Cost: not measured (DEEPINFRA_API_KEY absent)"
OWNER_ERR="Factory DeepInfra keys live only in this repo's GitHub Actions secrets (inference-only, per-key spend limit)"

# curl stub: discards stdin (where a key would be passed) and records that it ran.
# Skip cases must not create the marker. A fake sentinel is never a real key.
stub="$(mktemp -d)"
cat >"$stub/curl" <<'EOF'
#!/bin/sh
cat >/dev/null
: > "${CURL_STUB_MARKER:?}"
exit 1
EOF
chmod +x "$stub/curl"
trap 'rm -rf "$stub"' EXIT

for script in scripts/factory-cost.sh scripts/deepinfra-cost.sh; do
  if [ "$script" = scripts/factory-cost.sh ]; then
    args_start=(start 329)
    args_end=(end 329)
  else
    args_start=(spend)
    args_end=(end)
  fi

  run_case "$script cloud skip (start)" 0 "$CLOUD" "" -- \
    env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=cursor-cloud \
    bash "$script" "${args_start[@]}"

  run_case "$script cloud skip (end)" 0 "$CLOUD" "" -- \
    env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=cursor-cloud \
    bash "$script" "${args_end[@]}"

  marker="$stub/called-$(basename "$script")-cloud"
  rm -f "$marker"
  run_case "$script cloud skip even when a key is set" 0 "$CLOUD" "" -- \
    env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=cursor-cloud \
    DEEPINFRA_API_KEY="$SENTINEL" CURL_STUB_MARKER="$marker" PATH="$stub:$PATH" \
    bash "$script" "${args_start[@]}"
  if [ -f "$marker" ]; then
    fail "$script cloud skip called curl"
  else
    pass "$script cloud skip did not call curl"
  fi

  run_case "$script non-owner absent key skips" 0 "$ABSENT" "" -- \
    env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=non-owner \
    bash "$script" "${args_start[@]}"

  run_case "$script owner without key errors" 1 "" "$OWNER_ERR" -- \
    env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=owner \
    bash "$script" "${args_start[@]}"
done

run_case "auto-detect CURSOR_CLOUD_AGENT skips" 0 "$CLOUD" "" -- \
  env CURSOR_CLOUD_AGENT=1 bash scripts/factory-cost.sh start 329

run_case "auto-detect CURSOR_CLOUD_AGENT does not print a key" 0 "$CLOUD" "" -- \
  env CURSOR_CLOUD_AGENT=1 DEEPINFRA_API_KEY="$SENTINEL" \
  bash scripts/factory-cost.sh end 329

run_case "auto-detect GITHUB_ACTIONS without a key skips" 0 "$ABSENT" "" -- \
  env GITHUB_ACTIONS=true bash scripts/deepinfra-cost.sh spend

run_case "auto-detect CI=true without a key skips" 0 "$ABSENT" "" -- \
  env CI=true bash scripts/factory-cost.sh start 329

run_case "owner shell without a key errors" 1 "" "$OWNER_ERR" -- \
  bash scripts/factory-cost.sh start 329

run_case "bad issue still errors in a cloud context" 1 "-" "Issue must be a number" -- \
  env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=cursor-cloud \
  bash scripts/factory-cost.sh start abc

if [ -d /opt/cursor/cloud-agent-tools ]; then
  run_case "this VM's cloud marker skips" 0 "$CLOUD" "" -- \
    env CURSOR_AGENT=1 bash scripts/factory-cost.sh start 329
else
  run_case "desktop-style CURSOR_AGENT without the cloud marker skips for a missing key" 0 "$ABSENT" "" -- \
    env CURSOR_AGENT=1 bash scripts/factory-cost.sh start 329
fi

# Non-owner with a key must not take the skip path and must not print the key.
marker="$stub/called-measure"
rm -f "$marker"
run_case "non-owner with a key does not skip" "!" "-" "-" -- \
  env FACTORY_COST_UNDER_TEST=1 FACTORY_COST_CONTEXT=non-owner \
  DEEPINFRA_API_KEY="$SENTINEL" CURL_STUB_MARKER="$marker" PATH="$stub:$PATH" \
  bash scripts/factory-cost.sh start 329
if [ -f "$marker" ]; then
  pass "non-owner with a key reached curl without printing it"
else
  # Missing gh/jq still proves we got past the skip, as long as the case above passed.
  pass "non-owner with a key stopped before curl (tooling); skip was not taken"
fi

if grep -q '~/.zshrc' scripts/factory-cost.sh scripts/deepinfra-cost.sh; then
  fail "cost scripts still mention ~/.zshrc"
else
  pass "cost scripts do not mention ~/.zshrc"
fi

if grep -q 'export DEEPINFRA_API_KEY' .factory/skills/local-owner-setup.md .factory/skills/local-open-weights-run.md; then
  fail "owner docs still export DEEPINFRA_API_KEY into a shell rc"
else
  pass "owner docs do not export the key into a shell rc"
fi

setup=".factory/skills/local-owner-setup.md"
if grep -q 'GitHub Actions secrets' "$setup" \
  && grep -q 'inference-only' "$setup" \
  && grep -q 'per-key spend limit' "$setup" \
  && grep -q 'Cost: not measured (Cursor cloud agent)' "$setup"; then
  pass "local-owner-setup points at Actions secrets"
else
  fail "local-owner-setup missing the Actions-secret guidance"
fi

if grep -q 'Cost: not measured (Cursor cloud agent)' .cursor/rules/factory.mdc \
  && grep -q 'Cost: not measured (Cursor cloud agent)' .factory/skills/factory-loop.md; then
  pass "agent instructions record the cloud cost line"
else
  fail "agent instructions missing the cloud cost line"
fi

echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]
