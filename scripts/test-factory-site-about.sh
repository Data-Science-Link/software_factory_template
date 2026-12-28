#!/usr/bin/env bash
# About tab: ten stages from one data structure, mart-backed proof, empty runs.
# Offline. Does not collect runs, run dbt, or call the network.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"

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

render() {
  local data="$1" out="$2" mode="$3"
  shift 3
  "$PYTHON" scripts/factory-site.py \
    --repo-root . --data "$data" --out "$out" \
    --now "2026-11-11 12:00:00" --data-mode "$mode" "$@" >/dev/null
}

# ---- 1. sample marts: proof strip matches the fixture, not the spec's example ----
sample_data="$tmpdir/sample-data"
mkdir -p "$sample_data/marts"
"$PYTHON" scripts/factory-site-data.py \
  --source tests/site-data/sample-marts \
  --out "$sample_data/marts" >/dev/null
sample_out="$tmpdir/sample-out"
if render "$sample_data" "$sample_out" sample \
  && "$PYTHON" - "$sample_data" "$sample_out/index.html" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.pages.about import STAGES
from factory_site.currency import format_usd_rollup, format_usd_unit
from factory_site.pages.about_metrics import budget_figures, budget_line, load_marts, percent, proof_metrics

marts = load_marts(sys.argv[1])
metrics = proof_metrics(marts)
if not metrics:
    raise SystemExit("sample marts produced no proof metrics")
html = Path(sys.argv[2]).read_text(encoding="utf-8")
proof = html.split('id="proof"', 1)[1].split('id="what"', 1)[0]
need = [
    format_usd_rollup(metrics["spend"]),
    str(metrics["runs"]),
    format_usd_unit(metrics["avg"]),
    percent(metrics["share"]),
]
for text in need:
    shown = text.replace("<", "&lt;") if text.startswith("<") else text
    if shown not in proof:
        raise SystemExit("proof strip missing %s" % text)
line = budget_line(budget_figures(marts, "."))
if not line or line not in html:
    raise SystemExit("budget line missing: %r" % line)
for leaked in ("$0.62", "41 runs", "93%"):
    if leaked in html:
        raise SystemExit("spec example leaked: %s" % leaked)
if "Sample data" not in proof:
    raise SystemExit("sample badge missing from the proof strip")
if 'id="takeaway"' not in html or "Quick takeaway" not in html:
    raise SystemExit("about takeaway banner missing")
if "Why this vs. alternatives" not in html:
    raise SystemExit("about alternatives comparison missing")
for phrase in (
    "Vs ad-hoc chat or IDE coding",
    "Vs heavy multi-agent frameworks or locked-in platforms",
    "Vs a local GPU rig",
    "privacy and control choice",
):
    if phrase not in html:
        raise SystemExit("about comparison missing %s" % phrase)
order = [stage["id"] for stage in STAGES]
expect = [
    "idea", "triage", "spec", "human-review", "build",
    "review", "verify", "ship", "monitor", "feedback",
]
if order != expect:
    raise SystemExit("STAGES order %r" % order)
for stage_id in expect:
    if html.find('data-stage="%s"' % stage_id) < 0:
        raise SystemExit("missing stage %s" % stage_id)
    if 'id="stage-%s"' % stage_id not in html:
        raise SystemExit("no-JS list missing %s" % stage_id)
PY
then
  pass "sample proof strip matches the marts, and the ten stages are listed"
else
  fail "sample proof strip or stage list"
fi

# ---- 2. empty runs: empty state, no invented run count ----
empty_data="$tmpdir/empty-data"
mkdir -p "$empty_data/marts"
cp tests/site/fixtures/about/empty-runs/*.json "$empty_data/marts/"
empty_out="$tmpdir/empty-out"
if render "$empty_data" "$empty_out" sample \
  && "$PYTHON" - "$empty_out/index.html" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
proof = html.split('id="proof"', 1)[1].split('id="what"', 1)[0]
if "No factory runs recorded yet." not in proof:
    raise SystemExit("empty title missing")
if "Your first run will show up here." not in proof:
    raise SystemExit("empty hint missing")
if 'href="#try"' not in proof:
    raise SystemExit("empty state missing the Try it link")
if "Average per run" in proof or "Spent to date" in proof:
    raise SystemExit("empty proof still shows run stats")
PY
then
  pass "empty runs show the empty state instead of a run total"
else
  fail "empty runs state"
fi

# ---- 3. one run: mart figures win over budget.yml ----
one_data="$tmpdir/one-data"
mkdir -p "$one_data/marts"
cp tests/site/fixtures/about/one-run/*.json "$one_data/marts/"
one_out="$tmpdir/one-out"
if render "$one_data" "$one_out" live \
  && "$PYTHON" - "$one_out/index.html" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
proof = html.split('id="proof"', 1)[1].split('id="what"', 1)[0]
for text in ("$0.42", ">1<", "0%", "0 of 1 listed issues", "$0.25"):
    if text not in proof:
        raise SystemExit("proof strip missing %s" % text)
if ">1<" not in proof:
    raise SystemExit("run count 1 missing from the proof strip")
if "No factory runs recorded yet." in html:
    raise SystemExit("empty state shown for a one-run mart")
if "Sample data" in html:
    raise SystemExit("live render shows the sample badge")
line = "Budget: $3.00/week, $12.00/month; per-issue target $0.25, cap $2.00"
if line not in html:
    raise SystemExit("one-run budget line missing")
if "Budget: $2.50/week" in html:
    raise SystemExit("budget.yml overrode the mart budget")
PY
then
  pass "one-run mart supplies the proof strip and the budget line"
else
  fail "one-run proof strip"
fi

# ---- 4. repo name, callout, no personal names, no over-claim ----
name_out="$tmpdir/name-out"
if env -u FACTORY_SITE_REPO GITHUB_REPOSITORY=acme/widgets \
    "$PYTHON" scripts/factory-site.py \
      --repo-root . --data "$sample_data" --out "$name_out" \
      --now "2026-11-11 12:00:00" --data-mode sample >/dev/null \
  && "$PYTHON" - "$name_out/index.html" <<'PY'
import re, sys
html = open(sys.argv[1], encoding="utf-8").read()
if "widgets runs on a software factory" not in html:
    raise SystemExit("h1 missing repo name")
if "financial management of widgets" not in html:
    raise SystemExit("callout missing repo name")
if "how the factory is used and how to use it." not in html:
    raise SystemExit("callout idea missing")
for name in ("Michael", "Grok Bot"):
    if name in html:
        raise SystemExit("personal name %s" % name)
if re.search(r"\b(prevents|prevent|guarantees|guarantee|secure)\b", html, re.I):
    raise SystemExit("over-claim")
for legacy in ("id=\"active-factory-config\"", "Routing rules", "<h2>Roles</h2>", "Guard checks"):
    if legacy in html:
        raise SystemExit("legacy content %s" % legacy)
PY
then
  pass "repo name, callout, and no personal names or legacy architecture tables"
else
  fail "repo name or copy check"
fi

# ---- 5. size budgets and a byte-identical second render ----
copy_out="$tmpdir/sample-out-2"
if render "$sample_data" "$copy_out" sample \
  && diff -r "$sample_out" "$copy_out" >/dev/null \
  && "$PYTHON" - "$sample_out/index.html" <<'PY'
import gzip, sys
from pathlib import Path
page = Path(sys.argv[1]).read_bytes()
root = Path("scripts/factory-site-lib/factory_site/assets")
css = (root / "about.css").read_bytes()
js = (root / "about.js").read_bytes()
limits = (
    (len(page), 45 * 1024, "index.html"),
    (len(gzip.compress(page)), 14 * 1024, "index.html gzip"),
    (len(css), 8 * 1024, "about.css"),
    (len(js), 6 * 1024, "about.js"),
)
for size, limit, label in limits:
    if size > limit:
        raise SystemExit("%s is %d bytes, budget %d" % (label, size, limit))
print("sizes", [(label, size) for size, _limit, label in limits])
PY
then
  pass "About size budgets and byte-identical rebuild"
else
  fail "size budget or byte-identical rebuild"
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
