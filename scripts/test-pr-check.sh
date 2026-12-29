#!/usr/bin/env bash
# Test runner for scripts/pr-check.sh.
# Runs each fixture under tests/pr-check/ through pr-check.sh and checks
# that pass-* fixtures exit 0 and fail-* fixtures exit non-zero.
# For fail-* fixtures, a sibling .expect file must contain a substring of the FAIL line.
# Bash only, no new dependencies.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

passed=0
failed=0
total=0
fixtures_dir="tests/pr-check"

for fixture in "$fixtures_dir"/*.md; do
  [ -f "$fixture" ] || continue
  total=$((total + 1))
  name="$(basename "$fixture")"
  author_file="${fixture%.md}.author"
  branch_file="${fixture%.md}.branch"
  env_args=()
  if [ -f "$author_file" ]; then
    env_args+=(PR_AUTHOR="$(tr -d '\n\r' <"$author_file")")
  fi
  if [ -f "$branch_file" ]; then
    env_args+=(PR_BRANCH="$(tr -d '\n\r' <"$branch_file")")
  fi

  # Run pr-check.sh with just the fixture file (no files argument)
  set +e
  if [ "${#env_args[@]}" -gt 0 ]; then
    output="$(env "${env_args[@]}" bash scripts/pr-check.sh "$fixture" 2>&1)"
  else
    output="$(bash scripts/pr-check.sh "$fixture" 2>&1)"
  fi
  rc=$?
  set -e

  case "$name" in
    pass-*)
      if [ "$rc" -eq 0 ]; then
        echo "PASS  $name"
        passed=$((passed + 1))
      else
        echo "FAIL  $name (expected exit 0, got $rc)"
        echo "       $output" | head -3
        failed=$((failed + 1))
      fi
      ;;
    fail-*)
      expect_file="${fixture%.md}.expect"
      if [ "$rc" -ne 0 ]; then
        if [ ! -f "$expect_file" ]; then
          echo "FAIL  $name (missing $expect_file)"
          failed=$((failed + 1))
        elif ! grep -Fq "$(tr -d '\n' < "$expect_file")" <<<"$output" && ! grep -Fq "$(cat "$expect_file")" <<<"$output"; then
          echo "FAIL  $name (output missing expected FAIL substring from $(basename "$expect_file"))"
          echo "       expected contains: $(head -1 "$expect_file")"
          echo "       got: $(grep '^FAIL:' <<<"$output" | head -1)"
          failed=$((failed + 1))
        else
          echo "PASS  $name"
          passed=$((passed + 1))
        fi
      else
        echo "FAIL  $name (expected non-zero exit, got 0)"
        echo "       $output" | head -1
        failed=$((failed + 1))
      fi
      ;;
    *)
      echo "SKIP  $name (unknown prefix, not pass-* or fail-*)"
      total=$((total - 1))
      ;;
  esac
done

# #364: PR file-scope vs spec Files list (warn by default, fail when configured).
scope_dir="$(mktemp -d)"
mkdir -p "$scope_dir/factory/specs"
cat >"$scope_dir/factory/specs/issue-364.md" <<'SPEC'
<!-- factory-spec v1 -->
---
issue: 364
title: File scope fixture
---
## Files
- Edit: `scripts/pr-check.sh`
SPEC
printf '%s\n' '## Summary' 'Closes #364' 'AI disclosure: harness cursor; model test' >"$scope_dir/body.md"
printf '%s\n' 'scripts/pr-check.sh' 'factory/specs/issue-364.md' 'README.md' >"$scope_dir/files.txt"
set +e
warn_out="$(cd "$scope_dir" && PR_BODY="$(cat body.md)" PR_FILES="$(cat files.txt)" \
  bash "$OLDPWD/scripts/pr-check.sh" 2>&1)"
warn_rc=$?
fail_out="$(cd "$scope_dir" && FACTORY_FILE_SCOPE_MODE=fail PR_BODY="$(cat body.md)" PR_FILES="$(cat files.txt)" \
  bash "$OLDPWD/scripts/pr-check.sh" 2>&1)"
fail_rc=$?
ok_out="$(cd "$scope_dir" && PR_BODY="$(cat body.md)" PR_FILES="$(printf '%s\n' scripts/pr-check.sh factory/specs/issue-364.md)" \
  bash "$OLDPWD/scripts/pr-check.sh" 2>&1)"
ok_rc=$?
set -e
if [ "$warn_rc" -eq 0 ] && printf '%s\n' "$warn_out" | grep -q 'WARN:.*README.md'; then
  echo "PASS  file-scope unlisted path warns by default"
  passed=$((passed + 1))
else
  echo "FAIL  file-scope unlisted path warns by default (rc=$warn_rc)"
  echo "$warn_out" | head -8
  failed=$((failed + 1))
fi
total=$((total + 1))
if [ "$fail_rc" -ne 0 ] && printf '%s\n' "$fail_out" | grep -q 'FAIL:.*README.md'; then
  echo "PASS  file-scope unlisted path fails in fail mode"
  passed=$((passed + 1))
else
  echo "FAIL  file-scope unlisted path fails in fail mode (rc=$fail_rc)"
  echo "$fail_out" | head -8
  failed=$((failed + 1))
fi
total=$((total + 1))
if [ "$ok_rc" -eq 0 ] && ! printf '%s\n' "$ok_out" | grep -q 'file-scope:'; then
  echo "PASS  file-scope listed paths plus harness spec file pass"
  passed=$((passed + 1))
else
  echo "FAIL  file-scope listed paths plus harness spec file pass (rc=$ok_rc)"
  echo "$ok_out" | head -8
  failed=$((failed + 1))
fi
total=$((total + 1))
rm -rf "$scope_dir"

echo ""
echo "Results: $passed passed, $failed failed, $total total"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
