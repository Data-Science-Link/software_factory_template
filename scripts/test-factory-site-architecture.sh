#!/usr/bin/env bash
# Data & Architecture page: sections, manifest lineage, contract, decisions, budgets.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
PINNED_NOW="2026-11-11 12:00:00"
ROOT="$(pwd)"

passed=0
failed=0
tmpdir="$(mktemp -d)"
results="$ROOT/factory/dbt/target/run_results.json"
saved="$tmpdir/run_results.saved.json"
moved=0
cleanup() {
  if [ "${moved:-0}" -eq 1 ] && [ -f "$saved" ]; then
    mkdir -p "$(dirname "$results")"
    mv "$saved" "$results"
  fi
  rm -rf "$tmpdir"
}
trap cleanup EXIT
if [ -f "$results" ]; then
  mv "$results" "$saved"
  moved=1
fi

pass() { echo "PASS  $1"; passed=$((passed + 1)); }
fail() { echo "FAIL  $1"; failed=$((failed + 1)); }

data="$tmpdir/data"
mkdir -p "$data/marts"
"$PYTHON" scripts/factory-site-data.py \
  --source tests/site-data/sample-marts \
  --out "$data/marts" >/dev/null

render() {
  local out="$1"
  shift
  "$PYTHON" scripts/factory-site.py \
    --repo-root "$ROOT" \
    --out "$out" \
    --data "$data" \
    --now "$PINNED_NOW" \
    "$@" >/dev/null
}

out_a="$tmpdir/a"
out_b="$tmpdir/b"
render "$out_a" --data-mode sample
render "$out_b" --data-mode sample
html="$out_a/architecture.html"

if diff -q "$out_a/architecture.html" "$out_b/architecture.html" >/dev/null; then
  pass "two pinned architecture builds are byte-identical"
else
  fail "two pinned architecture builds are byte-identical"
fi

if "$PYTHON" - "$html" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
anchors = ["takeaway", "alternatives", "architecture", "pipeline", "dbt", "contract", "why"]
positions = []
for anchor in anchors:
    token = 'id="{}"'.format(anchor)
    at = html.find(token)
    if at < 0:
        raise SystemExit("missing anchor %s" % anchor)
    positions.append(at)
if positions != sorted(positions):
    raise SystemExit("anchors out of order %s" % positions)
for phrase in (
    "What it is",
    "Why it's here",
    "Where it lives",
    "Sample data",
    "Quick takeaway",
    "Why this vs. alternatives",
    "Vs a local GPU rig",
):
    if phrase not in html:
        raise SystemExit("missing %s" % phrase)
if "Michael" in html or "Grok Bot" in html:
    raise SystemExit("personal name on the page")
PY
then
  pass "sections are in order and block fields are on the page"
else
  fail "sections are in order and block fields are on the page"
fi

if "$PYTHON" - <<'PY'
import sys
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.pages.architecture_svg import diagram_problems

problems = diagram_problems(True) + diagram_problems(False)
if problems:
    raise SystemExit("diagram overlap: " + "; ".join(problems))
css = open("scripts/factory-site-lib/factory_site/assets/base.css", encoding="utf-8").read()
if "scroll-padding-top" not in css or "scroll-margin-top" not in css:
    raise SystemExit("sticky header offset missing from base.css")
PY
then
  pass "diagram edges and labels do not overlap, and anchors clear the header"
else
  fail "diagram edges and labels do not overlap, and anchors clear the header"
fi

if "$PYTHON" - "$html" <<'PY'
import sys
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.pages.architecture_data import (
    BLOCKS, DECISIONS, FEEDS, INTERNAL_MARTS, SINGULAR_SENTENCES,
    contract_rows, github_slug, layer_of, lineage_sets, load_manifest,
    load_schema, resource_nodes, singular_from_manifest, unmapped_marts,
)
from pathlib import Path

html = open(sys.argv[1], encoding="utf-8").read()
for block in BLOCKS:
    if 'id="arch-%s"' % block["id"] not in html:
        raise SystemExit("missing block %s" % block["id"])
    if block["title"] not in html:
        raise SystemExit("missing title %s" % block["title"])

manifest = load_manifest(".")
nodes = resource_nodes(manifest)
missing = unmapped_marts(nodes)
if missing:
    raise SystemExit("unmapped marts %s" % missing)
for node in nodes:
    name = node.get("name") or ""
    if 'id="model-%s"' % name not in html:
        raise SystemExit("catalog missing %s" % name)
    if 'data-model="%s"' % name not in html:
        raise SystemExit("lineage missing %s" % name)

upstream, _downstream, by_id = lineage_sets(nodes)
edges = 0
for node in nodes:
    uid = node.get("unique_id")
    edges += len(upstream.get(uid) or [])
    if layer_of(node) == "marts" and (node.get("name") in FEEDS or node.get("name") in INTERNAL_MARTS):
        if node.get("name") in FEEDS:
            edges += 1
got = html.count('class="dbt-lineage-edge"')
if got != edges:
    raise SystemExit("edge count %s != %s" % (got, edges))

schema = load_schema(".")
names = [row["name"] for row in contract_rows(schema)]
props = list((schema.get("properties") or {}).keys())
if names != props:
    raise SystemExit("contract fields drifted from the schema")
for name in names:
    if name not in html:
        raise SystemExit("contract table missing %s" % name)

for name in singular_from_manifest(manifest):
    sentence = SINGULAR_SENTENCES.get(name)
    if not sentence:
        raise SystemExit("no sentence for %s" % name)
    if sentence not in html:
        raise SystemExit("sentence not rendered for %s" % name)
sql_dir = Path("factory/dbt/tests")
for path in sorted(sql_dir.glob("assert_*.sql")):
    if path.stem not in SINGULAR_SENTENCES:
        raise SystemExit("singular test %s has no sentence" % path.stem)

log = Path(".factory/DECISIONS.md")
if not log.is_file():
    print("SKIP  decision headings (no .factory/DECISIONS.md)")
else:
    text = log.read_text(encoding="utf-8")
    for item in DECISIONS:
        if item["heading"] not in text:
            raise SystemExit("heading missing from decision log: %s" % item["heading"])
        slug = github_slug(item["heading"])
        if "#" + slug not in html:
            raise SystemExit("decision link missing slug %s" % slug)
PY
then
  pass "lineage, contract, singular tests, and decision headings match the repo"
else
  fail "lineage, contract, singular tests, and decision headings match the repo"
fi

if "$PYTHON" - "$html" "$out_a/assets/architecture.css" "$out_a/assets/architecture.js" <<'PY'
import gzip, sys
from pathlib import Path
html = Path(sys.argv[1])
raw = html.stat().st_size
packed = len(gzip.compress(html.read_bytes()))
css = Path(sys.argv[2]).stat().st_size
js = Path(sys.argv[3]).stat().st_size
limit_html, limit_gz, limit_css, limit_js = 70 * 1024, 20 * 1024, 10 * 1024, 14 * 1024
if raw > limit_html or packed > limit_gz or css > limit_css or js > limit_js:
    raise SystemExit("size raw=%s gzip=%s css=%s js=%s" % (raw, packed, css, js))
print("size raw=%s gzip=%s css=%s js=%s" % (raw, packed, css, js))
PY
then
  pass "architecture page, css, and js stay inside the size budget"
else
  fail "architecture page, css, and js stay inside the size budget"
fi

results="$ROOT/factory/dbt/target/run_results.json"
mkdir -p "$ROOT/factory/dbt/target"
cp tests/site/fixtures/run_results.json "$results"
out_r="$tmpdir/results"
render "$out_r" --data-mode live
rm -f "$results"
if grep -q "2 passed, 0 failed, 1 warned" "$out_r/architecture.html"; then
  pass "run_results.json pass and warn counts render"
else
  fail "run_results.json pass and warn counts render"
fi
if grep -q "not run in this build" "$html"; then
  pass "missing run_results says not run in this build"
else
  fail "missing run_results says not run in this build"
fi

# Empty manifest in a checkout with a target dir still merges the template models.
repo_empty="$tmpdir/empty-repo"
mkdir -p "$repo_empty/.factory" "$repo_empty/factory/dbt/target"
cp tests/site/fixtures/FACTORY.md "$repo_empty/.factory/FACTORY.md"
cp tests/site/fixtures/models.yaml "$repo_empty/.factory/models.yaml"
cp tests/site/fixtures/manifest-empty.json "$repo_empty/factory/dbt/target/manifest.json"
out_empty="$tmpdir/empty-out"
"$PYTHON" scripts/factory-site.py --repo-root "$repo_empty" --out "$out_empty" \
  --data "$data" --now "$PINNED_NOW" >/dev/null
if grep -q "mart_model_spend" "$out_empty/architecture.html" \
   && ! grep -q "This tab is not available yet" "$out_empty/architecture.html"; then
  pass "empty manifest degrades to the offline model graph"
else
  fail "empty manifest degrades to the offline model graph"
fi

repo_nd="$tmpdir/nodesc-repo"
mkdir -p "$repo_nd/.factory" "$repo_nd/factory/dbt/target"
cp tests/site/fixtures/FACTORY.md "$repo_nd/.factory/FACTORY.md"
cp tests/site/fixtures/models.yaml "$repo_nd/.factory/models.yaml"
cp tests/site/fixtures/manifest-no-description.json "$repo_nd/factory/dbt/target/manifest.json"
out_nd="$tmpdir/nodesc-out"
"$PYTHON" scripts/factory-site.py --repo-root "$repo_nd" --out "$out_nd" \
  --data "$data" --now "$PINNED_NOW" >/dev/null
if grep -q "no description" "$out_nd/architecture.html"; then
  pass "a model without a description stays readable"
else
  fail "a model without a description stays readable"
fi

# No target directory and no models: the dbt section says the tab is not available yet.
repo_none="$tmpdir/none-repo"
mkdir -p "$repo_none/.factory"
cp tests/site/fixtures/FACTORY.md "$repo_none/.factory/FACTORY.md"
cp tests/site/fixtures/models.yaml "$repo_none/.factory/models.yaml"
out_none="$tmpdir/none-out"
"$PYTHON" scripts/factory-site.py --repo-root "$repo_none" --out "$out_none" \
  --data "$data" --now "$PINNED_NOW" >/dev/null
if grep -q "This tab is not available yet" "$out_none/architecture.html"; then
  pass "a checkout with no dbt metadata shows the empty state"
else
  fail "a checkout with no dbt metadata shows the empty state"
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
