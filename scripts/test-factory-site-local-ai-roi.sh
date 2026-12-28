#!/usr/bin/env bash
# Local AI vs cloud ROI: math, zero-spend fallback, and rendered anchors.
# Offline. Does not collect runs, run dbt, or call the network.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
ROOT="$(pwd)"
PINNED_NOW="2026-11-11 12:00:00"

if ! "$PYTHON" -c "import yaml" 2>/dev/null; then
  echo "FAIL  PyYAML not installed; run: pip install -r requirements-factory.txt"
  exit 1
fi

passed=0
failed=0
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

pass() { echo "PASS  $1"; passed=$((passed + 1)); }
fail() { echo "FAIL  $1"; failed=$((failed + 1)); }

# ---- 1. ROI math, parallel streams, and the zero-spend fallback ----
if "$PYTHON" - <<'PY'
import sys
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.pages.local_ai_roi import cloud_anchor, evaluate

runs = [
    {"actual_cost_usd": 2.0, "duration_s": 3600},
    {"actual_cost_usd": 2.0, "duration_s": 3600},
]
prs = [{"pr": 1, "spend_usd": 1.0}, {"pr": 1, "spend_usd": 1.0}, {"pr": 2, "spend_usd": 2.0}]
monthly = [
    {"runs": 0, "spend_usd": 0},
    {"runs": 2, "spend_usd": 4.0},
    {"runs": 1, "spend_usd": 2.0},
]
anchor = cloud_anchor(runs, prs, monthly, {"mtd_variable_usd": 1.5, "fixed_costs_month_usd": 20})
assert anchor["spend_usd"] == 4.0
assert abs(anchor["duration_hours"] - 2.0) < 1e-9
assert abs(anchor["cost_per_hour"] - 2.0) < 1e-9
assert anchor["pr_count"] == 2
assert abs(anchor["pr_spend_usd"] - 4.0) < 1e-9
assert abs(anchor["cost_per_pr"] - 2.0) < 1e-9
assert anchor["months_with_runs"] == 2
assert abs(anchor["monthly_spend_usd"] - 3.0) < 1e-9
assert anchor["zero_spend"] is False

one = evaluate(anchor, 1000, 0, 0.16, 1)
assert one["status"] == "hours"
assert abs(one["break_even_hours"] - 500) < 1e-9
assert abs(one["equivalent_prs"] - 500) < 1e-9  # (2 * 500) / 2
assert abs(one["equivalent_months"] - 1000 / 3.0) < 1e-9

four = evaluate(anchor, 1000, 0, 0.16, 4)
assert abs(four["break_even_hours"] - one["break_even_hours"]) < 1e-9
assert abs(four["parallel_capital_usd"] - 4000) < 1e-9
assert four["serial_slowdown"] == 4

powered = evaluate(anchor, 1000, 1000, 1.0, 1)
assert abs(powered["power_usd_per_hour"] - 1.0) < 1e-9
assert abs(powered["break_even_hours"] - 1000) < 1e-9

never = evaluate(anchor, 1000, 1000, 3.0, 1)
assert never["status"] == "never"
assert never["break_even_hours"] is None

zero_anchor = cloud_anchor([], [], [], {"mtd_variable_usd": 0, "fixed_costs_month_usd": 20})
assert zero_anchor["zero_spend"] is True
zero = evaluate(zero_anchor, 2500, 250, 0.16, 4)
assert zero["status"] == "zero"
assert zero["break_even_hours"] is None
assert zero["equivalent_prs"] is None

nod = cloud_anchor(
    [{"actual_cost_usd": 5, "duration_s": None}],
    [{"pr": 9, "spend_usd": 5}],
    [{"runs": 1, "spend_usd": 5}],
    None,
)
assert nod["zero_spend"] is False
assert nod["cost_per_hour"] is None
missing = evaluate(nod, 100, 250, 0.16, 1)
assert missing["status"] == "no_duration"
assert abs(missing["hardware_only_prs"] - 20) < 1e-9
assert missing["break_even_hours"] is None

clamped = evaluate(anchor, -5, -10, -1, 0)
assert clamped["hardware_usd"] == 0
assert clamped["watts"] == 0
assert clamped["streams"] == 1
assert clamped["break_even_hours"] == 0

capped = evaluate(anchor, 100, 0, 0, 99)
assert capped["streams"] == 8
assert abs(capped["parallel_capital_usd"] - 800) < 1e-9
print("math ok")
PY
then
  pass "ROI math, parallel capital, and zero-spend fallback"
else
  fail "ROI math, parallel capital, and zero-spend fallback"
fi

# ---- 2. Sample render: anchors, static hours, assumptions ----
sample_data="$tmpdir/sample-data"
mkdir -p "$sample_data/marts"
"$PYTHON" scripts/factory-site-data.py \
  --source tests/site-data/sample-marts \
  --out "$sample_data/marts" >/dev/null
sample_out="$tmpdir/sample-out"
"$PYTHON" scripts/factory-site.py \
  --repo-root "$ROOT" --data "$sample_data" --out "$sample_out" \
  --now "$PINNED_NOW" --data-mode sample >/dev/null

if "$PYTHON" - "$sample_data" "$sample_out/index.html" "$sample_out/financials.html" <<'PY'
import re, sys
from pathlib import Path
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.currency import format_usd_rollup
from factory_site.pages.local_ai_roi import (
    DEFAULT_PRESET_ID,
    DEFAULT_STREAMS,
    DEFAULT_USD_PER_KWH,
    PRESETS,
    cloud_anchor_from_dir,
    continuous_phrase,
    evaluate,
    format_count,
    format_hours,
)

anchor = cloud_anchor_from_dir(sys.argv[1])
preset = next(item for item in PRESETS if item["id"] == DEFAULT_PRESET_ID)
result = evaluate(anchor, preset["hardware_usd"], preset["watts"], DEFAULT_USD_PER_KWH, DEFAULT_STREAMS)
if result["status"] != "hours":
    raise SystemExit("sample status %s" % result["status"])
if result["break_even_hours"] <= 10000:
    raise SystemExit("sample payback too short: %s" % result["break_even_hours"])
naive = preset["hardware_usd"] / anchor["cost_per_hour"]
if result["break_even_hours"] <= naive:
    raise SystemExit("electricity did not lengthen payback")
hours = format_hours(result["break_even_hours"])
index = Path(sys.argv[2]).read_text(encoding="utf-8")
financials = Path(sys.argv[3]).read_text(encoding="utf-8")
if 'id="cloud-vs-local"' not in index:
    raise SystemExit("about takeaway missing")
if 'href="financials.html#local-ai-roi"' not in index:
    raise SystemExit("about financials link missing")
for text in (
    "privacy and control decision",
    "not a cost decision",
    "metered cloud inference",
    "Sample data",
):
    if text not in index:
        raise SystemExit("index missing %r" % text)
if "Isolates runs from your workstation" in index:
    raise SystemExit("about still shows the long hardware graphic copy")
if re.search(r"\b(prevents|prevent|guarantees|guarantee|secure)\b", index, re.I):
    raise SystemExit("about over-claim")
for name in ("Michael", "Grok Bot"):
    if name in index or name in financials:
        raise SystemExit("personal name %s" % name)
if 'id="local-ai-roi"' not in financials:
    raise SystemExit("financials anchor missing")
need = [
    hours,
    continuous_phrase(result["break_even_hours"]),
    "Assumptions, not telemetry",
    "Sample data",
    "Workstation",
    "Mac Studio / pro rig",
    "Multi-GPU box",
    'id="roi-hardware"',
    'id="roi-watts"',
    'id="roi-kwh"',
    'id="roi-streams"',
    'value="0.16"',
    'value="4"',
    "Sources: fct_agent_runs, agg_spend_by_pr, agg_spend_monthly, rpt_run_rate.",
    format_count(result["equivalent_prs"], "PR", "PRs"),
    format_count(result["equivalent_months"], "month", "months"),
    format_usd_rollup(result["parallel_capital_usd"]),
    "Figures match the Workstation preset",
]
for text in need:
    if text not in financials:
        raise SystemExit("financials missing %r" % text)
if "Infinity" in financials or "NaN" in financials:
    raise SystemExit("non-finite number rendered")
# Static default is in the HTML, not injected by script.
block = financials.split('id="local-ai-roi"', 1)[1].split("<script", 1)[0]
if 'id="roi-headline"' not in block or hours not in block:
    raise SystemExit("headline hours are not in the static HTML")
print("sample hours", hours)
PY
then
  pass "sample About and Financials render the ROI anchor and static hours"
else
  fail "sample About and Financials render the ROI anchor and static hours"
fi

# ---- 3. Zero spend: fallback copy, no divide-by-zero ----
zero_data="$tmpdir/zero-data"
mkdir -p "$zero_data/marts"
for name in fct_agent_runs agg_spend_by_pr agg_spend_monthly rpt_run_rate; do
  src="tests/site/fixtures/marts/no-runs/$name.json"
  if [ -f "$src" ]; then
    cp "$src" "$zero_data/marts/$name.json"
  else
    echo "[]" >"$zero_data/marts/$name.json"
  fi
done
zero_out="$tmpdir/zero-out"
if "$PYTHON" scripts/factory-site.py \
    --repo-root "$ROOT" --data "$zero_data" --out "$zero_out" \
    --now "$PINNED_NOW" --data-mode live >/dev/null \
  && "$PYTHON" - "$zero_out/index.html" "$zero_out/financials.html" <<'PY'
import sys
from pathlib import Path
index = Path(sys.argv[1]).read_text(encoding="utf-8")
financials = Path(sys.argv[2]).read_text(encoding="utf-8")
for text in ("pennies per factory run", 'href="financials.html#local-ai-roi"'):
    if text not in index:
        raise SystemExit("index zero fallback missing %r" % text)
if "Sample data" in index or "Sample data" in financials:
    raise SystemExit("live zero render shows Sample data")
for text in (
    'id="local-ai-roi"',
    "No variable spend yet",
    "Assumptions, not telemetry",
    "Break-even hours appear once runs record a variable cost and a duration.",
    "No payback mark",
):
    if text not in financials:
        raise SystemExit("financials zero fallback missing %r" % text)
if "Infinity" in financials or "NaN" in financials:
    raise SystemExit("non-finite number in zero render")
PY
then
  pass "zero-spend fallback renders on About and Financials"
else
  fail "zero-spend fallback renders on About and Financials"
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
