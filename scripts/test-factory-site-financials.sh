#!/usr/bin/env bash
# Financials tab: executive summary, charts, forecast, and edge fixtures.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
ROOT="$(pwd)"
PINNED_NOW="2026-11-11 12:00:00"
FIXTURES="tests/site/fixtures/marts"
SAMPLE="tests/site-data/sample-marts"

passed=0
failed=0
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

fail() { echo "FAIL  $1"; failed=$((failed + 1)); return 1; }
pass() { echo "PASS  $1"; passed=$((passed + 1)); }

setup_data() {
  local dest="$1"
  mkdir -p "$dest/marts"
  "$PYTHON" scripts/factory-site-data.py --source "$SAMPLE" --out "$dest/marts" >/dev/null
  if [ -f tests/site/fixtures/issues.json ]; then
    "$PYTHON" scripts/factory-backlog.py \
      --from-json tests/site/fixtures/issues.json \
      --out "$dest/backlog.json" >/dev/null
  fi
}

render_site() {
  "$PYTHON" scripts/factory-site.py --repo-root "${3:-$ROOT}" --out "$2" --data "$1" \
    --now "$PINNED_NOW" --data-mode sample
}

data1="$tmpdir/sample"
out1="$tmpdir/out1"
setup_data "$data1"
render_site "$data1" "$out1" >/dev/null

if "$PYTHON" - "$out1/financials.html" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
needles = [
    "Quick takeaway",
    "Spend is metered, capped, and visible",
    "Why this vs. alternatives",
    "Vs ad-hoc chat or IDE coding",
    "Executive summary",
    ">On track<",
    "$0.00",
    "$2.50",
    "$0.03",
    "$10.00",
    "$0.09",
    "$0.0107",
    "$20.00",
    "29 min",
    "cap breaches: 0",
    "Sample data",
    'id="forecast"',
    "history median",
    "not enough history",
    "Planned work fits the monthly budget",
    "&lt;$0.01",
    "mart_monthly_cfo",
    "mart_model_efficiency",
    "agg_spend_by_pr",
    "Selected only",
    "All open issues",
    "Table fallback",
    "Predictions run 61.9% high",
    "0 runs had no prediction",
]
for needle in needles:
    if needle not in html:
        raise SystemExit("missing %r" % needle)
takeaway = html.find('id="takeaway"')
alternatives = html.find('id="alternatives"')
# Takeaway and alternatives sit above the executive summary.
summary = html.find('id="summary"')
if not (0 <= takeaway < alternatives < summary):
    raise SystemExit("takeaway order %s %s %s" % (takeaway, alternatives, summary))
# Executive summary is the first section.
budget = html.find('id="budget"')
forecast = html.find('id="forecast"')
if not (0 <= summary < budget < forecast):
    raise SystemExit("section order %s %s %s" % (summary, budget, forecast))
PY
then
  pass "executive summary, forecast, and sample numbers match the fixtures"
else
  fail "executive summary, forecast, and sample numbers match the fixtures"
fi

if "$PYTHON" - "$out1/financials.html" <<'PY'
import re, sys, xml.etree.ElementTree as ET
html = open(sys.argv[1], encoding="utf-8").read()
svgs = re.findall(r"<svg[^>]*>.*?</svg>", html, flags=re.S)
charts = [svg for svg in svgs if 'class="bar"' in svg or "bar-over" in svg]
if len(charts) < 2:
    raise SystemExit("charts %d" % len(charts))
for idx, svg in enumerate(charts[:2]):
    root = ET.fromstring(svg)
    bars = [el for el in root.iter() if el.tag.endswith("rect") and "bar" in (el.get("class") or "")]
    expect = 12 if idx == 0 else 6
    if len(bars) != expect:
        raise SystemExit("bars %d != %d" % (len(bars), expect))
    if not any(el.tag.endswith("line") and "budget-line" in (el.get("class") or "") for el in root.iter()):
        raise SystemExit("missing budget line")
if "Table fallback" not in html:
    raise SystemExit("missing table fallback")
PY
then
  pass "weekly and monthly SVG charts have budget lines and table fallbacks"
else
  fail "weekly and monthly SVG charts have budget lines and table fallbacks"
fi

missing=0
for source in rpt_run_rate agg_spend_weekly agg_spend_monthly agg_spend_by_issue rpt_issue_target_compliance agg_spend_by_model fct_forecast_vs_actual mart_spend_by_work_type mart_model_efficiency agg_spend_by_pr fct_planned_work_forecast; do
  grep -q "source: $source" "$out1/financials.html" || grep -q "sources: .*$source" "$out1/financials.html" || missing=$((missing + 1))
done
if [ "$missing" -eq 0 ]; then
  pass "every section has a footnote naming its source mart"
else
  fail "every section has a footnote naming its source mart"
fi

render_site "$data1" "$tmpdir/out2" >/dev/null
if cmp -s "$out1/financials.html" "$tmpdir/out2/financials.html"; then
  pass "second render is byte-identical with pinned build time"
else
  fail "second render is byte-identical with pinned build time"
fi

render_fixture() {
  local name="$1"
  local data="$tmpdir/fix-$name"
  local out="$tmpdir/site-$name"
  mkdir -p "$data/marts"
  "$PYTHON" scripts/factory-site-data.py --source "$SAMPLE" --out "$data/marts" >/dev/null
  for f in "$FIXTURES/$name"/*.json; do
    cp "$f" "$data/marts/$(basename "$f")"
  done
  render_site "$data" "$out" >/dev/null
  echo "$out/financials.html"
}

# no runs: empty executive state, no divide-by-zero
data_nr="$tmpdir/no-runs"
out_nr="$tmpdir/out-nr"
mkdir -p "$data_nr/marts"
for mart in rpt_run_rate agg_spend_weekly agg_spend_monthly agg_spend_by_issue agg_spend_by_model rpt_issue_target_compliance fct_forecast_vs_actual fct_agent_runs; do
  src="$FIXTURES/no-runs/$mart.json"
  if [ -f "$src" ]; then
    cp "$src" "$data_nr/marts/$mart.json"
  else
    echo "[]" >"$data_nr/marts/$mart.json"
  fi
done
if render_site "$data_nr" "$out_nr" >/dev/null && grep -q "No runs yet" "$out_nr/financials.html"; then
  pass "no-runs fixture shows an empty executive summary"
else
  fail "no-runs fixture shows an empty executive summary"
fi

watch_html="$(render_fixture watch)"
if grep -q ">Watch<" "$watch_html"; then
  pass "watch fixture at the warn threshold is Watch"
else
  fail "watch fixture at the warn threshold is Watch"
fi

partial_html="$(render_fixture partial-week)"
if grep -q ">On track<" "$partial_html"; then
  pass "partial-week fixture stays on track"
else
  fail "partial-week fixture stays on track"
fi

over_html="$(render_fixture over-budget)"
if grep -q ">Over budget<" "$over_html" && grep -q 'class="bar-over"' "$over_html" && grep -q ">over<" "$over_html"; then
  pass "over-budget fixture marks bars with color and text"
else
  fail "over-budget fixture marks bars with color and text"
fi

at_html="$(render_fixture at-budget)"
if grep -q ">Over budget<" "$at_html"; then
  pass "exactly-at-budget month is over budget"
else
  fail "exactly-at-budget month is over budget"
fi

zb_root="$tmpdir/zb-root"
mkdir -p "$zb_root/factory"
cat >"$zb_root/factory/budget.yml" <<'EOF'
monthly_usd: 0
weekly_usd: 0
issue_target_usd: 0.15
issue_cap_usd: 1.00
fixed_costs_monthly_usd: 20
actions_minutes_month: 2000
warn_pct: 80
EOF
data_zb="$tmpdir/zero-budget"
out_zb="$tmpdir/out-zb"
mkdir -p "$data_zb/marts"
"$PYTHON" scripts/factory-site-data.py --source "$SAMPLE" --out "$data_zb/marts" >/dev/null
for f in "$FIXTURES/zero-budget"/*.json; do cp "$f" "$data_zb/marts/"; done
render_site "$data_zb" "$out_zb" "$zb_root" >/dev/null
if grep -q "no budget set" "$out_zb/financials.html" && grep -q ">No cap set<" "$out_zb/financials.html"; then
  pass "zero-budget fixture shows no budget set"
else
  fail "zero-budget fixture shows no budget set"
fi

null_html="$(render_fixture null-prediction)"
if grep -q "had no prediction" "$null_html" && grep -q "null predictions were excluded" "$null_html"; then
  pass "null predictions are excluded and counted"
else
  fail "null predictions are excluded and counted"
fi

none_html="$(render_fixture no-planned)"
if grep -q "Nothing is selected for the factory yet" "$none_html"; then
  pass "no planned issues shows the empty forecast state"
else
  fail "no planned issues shows the empty forecast state"
fi

over_plan="$(render_fixture planned-over)"
if grep -q "Planned work would exceed it by" "$over_plan"; then
  pass "planned total above the remaining budget says so"
else
  fail "planned total above the remaining budget says so"
fi

neg="$tmpdir/neg"
mkdir -p "$neg/marts"
"$PYTHON" scripts/factory-site-data.py --source "$SAMPLE" --out "$neg/marts" >/dev/null
"$PYTHON" - "$neg/marts/agg_spend_weekly.json" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
data = json.loads(path.read_text(encoding="utf-8"))
rows = data["rows"] if isinstance(data, dict) else data
rows[0]["spend_usd"] = -1.0
path.write_text(json.dumps({"model": "agg_spend_weekly", "rows": rows}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
PY
set +e
render_site "$neg" "$tmpdir/out-neg" >/dev/null 2>"$tmpdir/neg.err"
rc=$?
set -e
if [ "$rc" -ne 0 ]; then
  pass "negative spend is rejected loudly"
else
  fail "negative spend is rejected loudly"
fi

if ! grep -qiE 'script[^>]*src=["'\'']https?:' "$out1/financials.html" \
  && grep -q 'assets/financials.js' "$out1/financials.html" \
  && grep -q 'data-fin-switch="budget"' "$out1/financials.html" \
  && grep -q 'data-fin-switch="forecast"' "$out1/financials.html" \
  && grep -q 'id="financials-export-work-type-csv"' "$out1/financials.html"; then
  pass "toggles and CSV export are present and scripts stay local"
else
  fail "toggles and CSV export are present and scripts stay local"
fi

# Both views are in the HTML, so the page is readable with JS off.
if grep -q 'data-fin-value="week"' "$out1/financials.html" \
  && grep -q 'data-fin-value="month"' "$out1/financials.html" \
  && grep -q 'data-fin-value="selected"' "$out1/financials.html" \
  && grep -q 'data-fin-value="all"' "$out1/financials.html"; then
  pass "both toggle views are in the HTML for JS-off reading"
else
  fail "both toggle views are in the HTML for JS-off reading"
fi

raw=$(wc -c <"$out1/financials.html")
gz=$("$PYTHON" -c 'import gzip,sys; print(len(gzip.compress(open(sys.argv[1],"rb").read())))' "$out1/financials.html")
css=$(wc -c <"$out1/assets/financials.css")
js=$(wc -c <"$out1/assets/financials.js")
if [ "$raw" -le 61440 ] && [ "$gz" -le 18432 ] && [ "$css" -le 8192 ] && [ "$js" -le 12400 ]; then
  pass "financials page, css, and js are within size budgets ($raw raw, $gz gzip)"
else
  fail "financials page, css, and js are within size budgets ($raw raw, $gz gzip, css $css, js $js)"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]
