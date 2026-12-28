#!/usr/bin/env bash
# Wrapper so test-all.sh runs the adopter zero-touch regression in tests/.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
if "$py" -c "import pytest" 2>/dev/null; then
  "$py" -m pytest -q tests/adopter-zero-touch/test_zero_touch.py
else
  "$py" tests/adopter-zero-touch/test_zero_touch.py
fi
echo "Results: 1 passed, 0 failed"
