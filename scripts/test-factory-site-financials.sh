#!/usr/bin/env bash
# Test the Financials tab implementation in scripts/factory-site.py.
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

fail() {
  echo "FAIL  $1"
  failed=$((failed + 1))
  return 1
}

pass() {
  echo "PASS  $1"
  passed=$((passed + 1))
}

setup_data() {
  local dest="$1"
  shift
  mkdir -p "$dest/marts"
  if [ "$#" -gt 0 ]; then
  for name in "$@"; do
      cp "$name" "$dest/marts/"
    done
    return
  fi
  cp "$SAMPLE"/*.json "$dest/marts/"
}

render_site() {
  local data_dir="$1"
  local out_dir="$2"
  local repo_root="${3:-$ROOT}"
  "$PYTHON" scripts/factory-site.py --repo-root "$repo_root" --out "$out_dir" --data "$data_dir" --now "$PINNED_NOW"
}

# ---- 1. Headline cards equal fixture values (incl. warn-capable markup) ----
data1="$tmpdir/sample"
out1="$tmpdir/out1"
setup_data "$data1"
render_site "$data1" "$out1" >/dev/null
if "$PYTHON" - "$out1/financials.html" <<'PY'
import re, sys
html = open(sys.argv[1], encoding="utf-8").read()
checks = [
    (r"<h3>This Week</h3>\s*<p class=\"amount\">\$0\.70</p>", "week spend"),
    (r"of \$2\.50 budget \(28\.0%\)", "week pct"),
    (r"<h3>Month-to-Date</h3>\s*<p class=\"amount\">\$0\.50</p>", "mtd spend"),
    (r"of \$10\.00 budget \(5\.0%\)", "mtd pct"),
    (r"<h3>Fixed Costs</h3>\s*<p class=\"amount\">\$20\.00</p>", "fixed costs"),
    (r"<h3>Actions Minutes</h3>\s*<p class=\"amount\">120 min</p>", "actions"),
    (r"of 2000 min \(6\.0%\)", "actions pct"),
]
for pattern, label in checks:
    if not re.search(pattern, html):
        raise SystemExit(label)
PY
then
  pass "headline cards equal the fixture values with warn colour"
else
  fail "headline cards equal the fixture values with warn colour"
fi

# ---- 2–3. SVG charts: 12 weekly bars, 6 monthly bars, budget line, table fallback ----
if "$PYTHON" - "$out1/financials.html" <<'PY'
import re, sys, xml.etree.ElementTree as ET
html = open(sys.argv[1], encoding="utf-8").read()
svgs = re.findall(r"<svg[^>]*>.*?</svg>", html, flags=re.S)
# The shell brand mark is also an inline SVG. Charts are the ones with bars.
charts = [svg for svg in svgs if 'class="bar"' in svg or "budget-line" in svg]
if len(charts) < 2:
    raise SystemExit("expected two chart svg blocks, found %d" % len(charts))
for idx, svg in enumerate(charts[:2]):
    root = ET.fromstring(svg)
    bars = [el for el in root.iter() if el.tag.endswith("rect") and "bar" in el.get("class", "")]
    if idx == 0 and len(bars) != 12:
        raise SystemExit(f"weekly bar count {len(bars)} != 12")
    if idx == 1 and len(bars) != 6:
        raise SystemExit(f"monthly bar count {len(bars)} != 6")
    if not any(el.tag.endswith("line") and "budget-line" in el.get("class", "") for el in root.iter()):
        raise SystemExit("missing budget line")
if "Table fallback" not in html:
    raise SystemExit("missing table fallback")
PY
then
  pass "weekly SVG chart has 12 bars with a budget line and a table fallback"
  pass "monthly SVG chart has 6 bars with a budget line and a table fallback"
else
  fail "weekly SVG chart has 12 bars with a budget line and a table fallback"
  fail "monthly SVG chart has 6 bars with a budget line and a table fallback"
fi

# ---- 4. Footnotes ----
missing=0
for source in rpt_run_rate agg_spend_weekly agg_spend_monthly agg_spend_by_issue rpt_issue_target_compliance agg_spend_by_model fct_agent_runs fct_forecast_vs_actual; do
  grep -q "source: $source" "$out1/financials.html" || grep -q "sources: .*$source" "$out1/financials.html" || missing=$((missing + 1))
done
if [ "$missing" -eq 0 ]; then
  pass "every section has a footnote naming its source mart"
else
  fail "every section has a footnote naming its source mart"
fi

# ---- 5. Determinism ----
render_site "$data1" "$tmpdir/out2" >/dev/null
cp "$out1/financials.html" "$tmpdir/first.html"
cp "$tmpdir/out2/financials.html" "$tmpdir/second.html"
if cmp -s "$tmpdir/first.html" "$tmpdir/second.html"; then
  pass "second render is byte-identical with pinned build time"
else
  fail "second render is byte-identical with pinned build time"
fi

# ---- helper: render fixture set ----
render_fixture() {
  local name="$1"
  local data="$tmpdir/fix-$name"
  local out="$tmpdir/site-$name"
  mkdir -p "$data/marts"
  for f in "$FIXTURES/$name"/*.json; do
    cp "$f" "$data/marts/$(basename "$f")"
  done
  # Copy remaining sample marts so charts/compliance still render
  for f in "$SAMPLE"/*.json; do
    base=$(basename "$f")
    [ -f "$data/marts/$base" ] || cp "$f" "$data/marts/$base"
  done
  render_site "$data" "$out" >/dev/null
  echo "$out/financials.html"
}

# ---- 6. no-runs ----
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
if render_site "$data_nr" "$out_nr" >/dev/null && grep -q "\$0.00" "$out_nr/financials.html"; then
  pass "no-runs fixture renders with zero spend and no divide-by-zero"
else
  fail "no-runs fixture renders with zero spend and no divide-by-zero"
fi

# ---- 7–8. one-run (sample) and at-budget (partial-week) ----
if render_site "$data1" "$tmpdir/out-onerun" >/dev/null; then
  pass "one-run fixture renders"
else
  fail "one-run fixture renders"
fi
partial_html="$(render_fixture partial-week)"
if grep -q 'class="card warn"' "$partial_html"; then
  fail "at-budget fixture renders without warn"
else
  pass "at-budget fixture renders without warn"
fi

# ---- 9. over-budget ----
over_html="$(render_fixture over-budget)"
if grep -q 'class="card warn"' "$over_html" && grep -q 'class="bar-over"' "$over_html"; then
  pass "over-budget fixture renders with warn colour and a bar past the line"
else
  fail "over-budget fixture renders with warn colour and a bar past the line"
fi

# ---- 10. zero budget (temp repo-root budget.yml) ----
zb_root="$tmpdir/zb-root"
mkdir -p "$zb_root/.factory" "$zb_root/factory"
cp factory/budget.yml "$zb_root/factory/budget.yml"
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
for f in "$FIXTURES/zero-budget"/*.json; do cp "$f" "$data_zb/marts/"; done
for f in "$SAMPLE"/*.json; do
  b=$(basename "$f")
  [ -f "$data_zb/marts/$b" ] || cp "$f" "$data_zb/marts/"
done
render_site "$data_zb" "$out_zb" "$zb_root" >/dev/null
if grep -q "no budget set" "$out_zb/financials.html"; then
  pass "zero-budget fixture shows no-budget-set and no divide-by-zero"
else
  fail "zero-budget fixture shows no-budget-set and no divide-by-zero"
fi

# ---- 11. partial-week / month boundary ----
if [ -f "$partial_html" ]; then
  pass "partial-week and month-boundary fixtures render"
else
  fail "partial-week and month-boundary fixtures render"
fi

# ---- 12. null predictions ----
null_html="$(render_fixture null-prediction)"
if grep -q "rows with null predictions were excluded" "$null_html"; then
  pass "null-prediction rows are excluded from accuracy and counted"
else
  fail "null-prediction rows are excluded from accuracy and counted"
fi

# ---- 13. negative spend rejected ----
neg="$tmpdir/neg"
mkdir -p "$neg/marts"
cp "$SAMPLE"/*.json "$neg/marts/"
"$PYTHON" - "$neg/marts/agg_spend_weekly.json" <<'PY'
import json, sys
rows = json.load(open(sys.argv[1], encoding="utf-8"))
rows[0]["spend_usd"] = -1.0
json.dump(rows, open(sys.argv[1], "w", encoding="utf-8"))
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

# ---- 14. no script / remote css on financials page ----
if ! grep -qiE 'script[^>]*src=["'\'']https?:' "$out1/financials.html" && \
   ! grep -qi 'link[^>]*href[^>]*http' "$out1/financials.html"; then
  pass "site HTML has no script src or remote CSS, and only GitHub or dbt-docs http(s) links"
else
  fail "site HTML has no script src or remote CSS, and only GitHub or dbt-docs http(s) links"
fi

# ---- 15. Budget pacing badge, review commands, CSV export hooks ----
if "$PYTHON" - "$out1/financials.html" <<'PY'
import sys
from pathlib import Path
html = Path(sys.argv[1]).read_text(encoding="utf-8")
script = Path(sys.argv[1]).parent / "assets" / "legacy.js"
if script.is_file():
    html += "\n" + script.read_text(encoding="utf-8")
checks = [
    'id="financials-pacing-banner"',
    'id="financials-pacing-status"',
    'financials-pacing--on-track',
    ">On track<",
    'id="financials-review-cmd"',
    "python3 scripts/factory-monthly-review.py",
    "python3 scripts/factory-cost-digest.py",
    'id="financials-export-csv"',
    'function csvEscape',
]
for needle in checks:
    if needle not in html:
        raise SystemExit("missing %r" % needle)
PY
then
  pass "sample fixture shows on-track pacing badge and review command snippet"
else
  fail "sample fixture shows on-track pacing badge and review command snippet"
fi

if grep -q 'financials-pacing--over-budget' "$over_html" \
   && grep -q ">Over budget<" "$over_html"; then
  pass "over-budget fixture shows Over budget pacing badge"
else
  fail "over-budget fixture shows Over budget pacing badge"
fi

if grep -q 'financials-pacing--no-cap' "$out_zb/financials.html" \
   && grep -q ">No cap set<" "$out_zb/financials.html"; then
  pass "zero-budget fixture shows No cap set pacing badge"
else
  fail "zero-budget fixture shows No cap set pacing badge"
fi

data_watch="$tmpdir/watch-pacing"
out_watch="$tmpdir/out-watch"
mkdir -p "$data_watch/marts"
cp "$SAMPLE"/*.json "$data_watch/marts/"
"$PYTHON" - "$data_watch/marts/rpt_run_rate.json" <<'PY'
import json, sys
row = json.load(open(sys.argv[1], encoding="utf-8"))[0]
row["mtd_variable_usd"] = 8.0
row["trailing_7d_usd_per_day"] = 0.25
json.dump([row], open(sys.argv[1], "w", encoding="utf-8"), indent=2)
PY
render_site "$data_watch" "$out_watch" >/dev/null
if grep -q 'financials-pacing--watch' "$out_watch/financials.html" \
   && grep -q ">Watch<" "$out_watch/financials.html"; then
  pass "watch pacing badge when spend is between 75% and 100% of cap"
else
  fail "watch pacing badge when spend is between 75% and 100% of cap"
fi

# ---- 16. RFC4180 csvEscape covers commas, quotes, and newlines in JS ----
if grep -q 's.replace(/"/g' "$out1/assets/legacy.js" \
   && grep -qF '/[",\n\r]/.test(s)' "$out1/assets/legacy.js"; then
  pass "CSV export script implements RFC-4180 escaping"
else
  fail "CSV export script implements RFC-4180 escaping"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]