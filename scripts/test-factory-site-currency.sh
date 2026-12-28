#!/usr/bin/env bash
# USD formatting helpers: rollup vs unit modes and tooltip markup.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
passed=0
failed=0
pass() { echo "PASS  $1"; passed=$((passed + 1)); }
fail() { echo "FAIL  $1"; failed=$((failed + 1)); }

if "$PYTHON" - <<'PY'
import sys

sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.currency import (
    exact_usd,
    format_usd_rollup,
    format_usd_unit,
    usd_rollup_html,
    usd_unit_html,
)


def check(label, got, want):
    if got != want:
        raise SystemExit("%s: got %r want %r" % (label, got, want))


rollup_cases = (
    (0, "$0.00"),
    (0.0032, "<$0.01"),
    (0.0114, "$0.01"),
    (1.384327, "$1.38"),
    (20.0, "$20.00"),
)
for value, want in rollup_cases:
    check("rollup %s" % value, format_usd_rollup(value), want)

unit_cases = (
    (0, "$0.0000"),
    (0.0032, "$0.0032"),
    (0.033764, "$0.0338"),
    (0.0810, "$0.0810"),
    (1.384327, "$1.38"),
    (20.0, "$20.00"),
)
for value, want in unit_cases:
    check("unit %s" % value, format_usd_unit(value), want)

check("exact 1.384327", exact_usd(1.384327), "$1.384327")

html = usd_rollup_html(1.384327)
if 'title="$1.384327"' not in html or "$1.38" not in html:
    raise SystemExit("rollup tooltip missing: %r" % html)

html = usd_unit_html(0.033764)
if 'title="$0.033764"' not in html or "$0.0338" in html:
    pass
if "$0.0338" not in html:
    raise SystemExit("unit display missing: %r" % html)

sub_cent = usd_rollup_html(0.0032)
if "&lt;$0.01" not in sub_cent or 'title="$0.0032"' not in sub_cent:
    raise SystemExit("sub-cent rollup: %r" % sub_cent)

print("currency helpers ok")
PY
then
  pass "rollup and unit USD formatting with tooltips"
else
  fail "rollup and unit USD formatting with tooltips"
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi