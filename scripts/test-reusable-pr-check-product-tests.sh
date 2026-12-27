#!/usr/bin/env bash
# Regression: product repos with tests/ but no template fixture subtrees must not run
# template self-tests in reusable-pr-check (v0.1.7, Refs #156).
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
helper="$root/scripts/factory-run-template-selftest.sh"
reusable="$root/.github/workflows/reusable-pr-check.yml"
passed=0
failed=0

ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

# Minimal product repo: tracked Python tests/, no template fixture trees.
repo="$work/perspectiverse-like"
git init -q "$repo"
mkdir -p "$repo/tests/unit"
printf '%s\n' 'def test_smoke():' '    assert True' >"$repo/tests/unit/test_smoke.py"
printf '%s\n' '# product' >"$repo/README.md"
git -C "$repo" add README.md tests/unit/test_smoke.py
git -C "$repo" -c user.email=t@example.invalid -c user.name=t commit -q -m init

mkdir -p "$repo/scripts"
cp "$helper" "$repo/scripts/factory-run-template-selftest.sh"
chmod +x "$repo/scripts/factory-run-template-selftest.sh"

run_skip() {
  local label="$1" fixture="$2" script="$3"
  local out rc
  set +e
  out="$(git -C "$repo" rev-parse --show-toplevel >/dev/null && (
    cd "$repo"
    bash scripts/factory-run-template-selftest.sh "$fixture" "$script"
  ) 2>&1)"
  rc=$?
  set -e
  if [ "$rc" -eq 0 ] && printf '%s\n' "$out" | grep -q "SKIP  template self-test $script"; then
    ok "$label"
  else
    bad "$label (expected SKIP exit 0, got rc=$rc)"
    printf '%s\n' "$out" | head -8
  fi
}

run_skip "predict self-test skipped without tests/predict" tests/predict scripts/test-predict-cost.sh
run_skip "pr-check fixtures skipped without tests/pr-check" tests/pr-check scripts/test-pr-check.sh
run_skip "run-records fixtures skipped without tests/run-records" tests/run-records scripts/test-run-records.sh

# Workflow wiring: reusable-pr-check must gate template self-tests on fixture dirs.
for pair in \
  "tests/run-records:scripts/test-run-records.sh" \
  "tests/site/fixtures:scripts/test-factory-site.sh" \
  "tests/site-data/sample-marts:scripts/test-factory-site-data.sh" \
  "tests/pr-check:scripts/test-pr-check.sh" \
  "tests/predict:scripts/test-predict-cost.sh" \
  "tests/specs:scripts/test-spec-check.sh" \
  "tests/opencode-capture-usage:scripts/test-opencode-capture-usage.sh"; do
  fixture="${pair%%:*}"
  script="${pair##*:}"
  if grep -qF "factory-run-template-selftest.sh $fixture $script" "$reusable"; then
    ok "reusable-pr-check gates $script on $fixture"
  else
    bad "reusable-pr-check missing gate for $script ($fixture)"
  fi
done

echo ""
echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]