# Long multi-line Verification bash (regression: must not hang parsing pytest targets).
set -euo pipefail
echo "preflight"
for i in 1 2 3 4 5 6 7 8 9 10; do
  echo "loop $i"
done
python3 -m venv .verify-venv
. .verify-venv/bin/activate
pip install -q pytest
bash scripts/opencode-artifact-scan.sh --list-protected >/dev/null || true
python3 -m pytest tests/unit/test_a.py tests/unit/test_b.py -q
pytest tests/integration/test_pilot.py -q --tb=short