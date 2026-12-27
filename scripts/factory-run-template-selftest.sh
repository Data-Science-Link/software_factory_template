#!/usr/bin/env bash
# Run a factory template self-test only when its fixture directory exists (#156, v0.1.7).
# Product repos may track their own tests/ tree without template fixture subtrees
# (e.g. tests/predict/, tests/run-records/).
set -euo pipefail

fixture_dir="${1:?fixture directory required}"
test_script="${2:?test script path required}"
shift 2 || true

root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
cd "$root"

if [ ! -d "$fixture_dir" ]; then
  echo "SKIP  template self-test $test_script (missing fixture dir $fixture_dir)"
  exit 0
fi

if [ ! -f "$test_script" ]; then
  echo "FAIL  template self-test helper: missing $test_script" >&2
  exit 1
fi

exec bash "$test_script" "$@"