#!/usr/bin/env bash
# Test scripts/factory-site.py and scripts/factory-site-build.sh --sample.
# Renders from committed fixtures under tests/site/fixtures/ and
# tests/site-data/sample-marts/; never invokes scripts/factory-collect-runs.py,
# never runs a live dbt build/dbt run, and makes no network calls.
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

# Build a temporary repo-root with the site assets and given FACTORY.md/models.yaml.
make_root() {
  local root="$1" fact="$2" models="$3"
  mkdir -p "$root/.factory"
  cp "$fact" "$root/.factory/FACTORY.md"
  cp "$models" "$root/.factory/models.yaml"
}

# ---- test 1: build --sample writes the three pages and two redirects offline ----
build_out="$tmpdir/build.log"
if (cd "$(git rev-parse --show-toplevel)" \
    && bash scripts/factory-site-build.sh --sample >"$build_out" 2>&1) \
    && [ -f site/index.html ] \
    && [ -f site/financials.html ] \
    && [ -f site/architecture.html ] \
    && [ -f site/backlog.html ] \
    && [ -f site/dbt.html ]; then
  if grep -q "SKIP  collect runs" "$build_out"; then
    echo "PASS  site renders the three pages and two redirects offline"
    passed=$((passed + 1))
  else
    echo "FAIL  build --sample did not skip collect runs"
    cat "$build_out"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  build --sample did not write the HTML files"
  cat "$build_out" 2>/dev/null || true
  failed=$((failed + 1))
fi

# ---- test 2: build --sample copies the design-system assets into site/assets/ ----
if [ -f site/assets/tokens.css ] && [ -f site/assets/base.css ] \
   && [ -f site/assets/components.css ] && [ -f site/assets/site.js ]; then
  echo "PASS  build --sample copies design-system assets into site/assets/"
  passed=$((passed + 1))
else
  echo "FAIL  build --sample did not copy design-system assets into site/assets/"
  failed=$((failed + 1))
fi

# ---- test 3: about shows price chips from models.yaml, not the routing table ----
root2="$tmpdir/root2"
make_root "$root2" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
out2="$tmpdir/out2"
if "$PYTHON" scripts/factory-site.py --repo-root "$root2" --out "$out2" --now "2026-11-11 12:00:00" >/dev/null; then
  idx="$out2/index.html"
  if "$PYTHON" - "$idx" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
if "Routing rules" in html:
    raise SystemExit("routing table still on About")
flash = html.find("deepseek-ai/DeepSeek-V4-Flash-0731")
pro = html.find("deepseek-ai/DeepSeek-V4-Pro-0813")
if flash < 0 or pro < 0 or flash > pro:
    raise SystemExit("price chips missing or out of file order")
PY
  then
    echo "PASS  about shows model price chips and not the routing-rules table"
    passed=$((passed + 1))
  else
    echo "FAIL  about price chips missing or routing table still present"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed on fixtures"
  failed=$((failed + 1))
fi

# ---- test 4: malicious model ids are html.escape-d (no raw <script>) ----
root3="$tmpdir/root3"
bad_models="$tmpdir/bad-models.yaml"
"$PYTHON" - "$bad_models" <<'PY'
import sys
import yaml
with open("tests/site/fixtures/models.yaml", encoding="utf-8") as handle:
    data = yaml.safe_load(handle)
data["models"] = [
    {"id": "<script>alert(1)</script>", "price_in_per_mtok": 0.01, "price_out_per_mtok": 0.02},
    {"id": "<img src=x onerror=alert(1)>", "price_in_per_mtok": 0.01, "price_out_per_mtok": 0.02},
]
with open(sys.argv[1], "w", encoding="utf-8") as handle:
    yaml.safe_dump(data, handle, sort_keys=False)
PY
make_root "$root3" tests/site/fixtures/malicious.md "$bad_models"
out3="$tmpdir/out3"
if "$PYTHON" scripts/factory-site.py --repo-root "$root3" --out "$out3" --now "2026-11-11 12:00:00" >/dev/null; then
  idx3="$out3/index.html"
  if ! grep -qF "<script>alert(1)</script>" "$idx3" \
     && ! grep -qF "<img src=x onerror=alert(1)>" "$idx3" \
     && grep -qF "&lt;script&gt;alert(1)&lt;/script&gt;" "$idx3" \
     && grep -qF "&lt;img src=x onerror=alert(1)&gt;" "$idx3"; then
    echo "PASS  malicious model id is html.escape-d (no raw <script>)"
    passed=$((passed + 1))
  else
    echo "FAIL  malicious model id was not escaped"
    grep -n "script\|img" "$idx3" || true
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed on malicious fixture"
  failed=$((failed + 1))
fi

# ---- test 5: renamed FACTORY.md heading shows section-not-found note ----
root4="$tmpdir/root4"
make_root "$root4" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
# Rename the "## Loop" heading so the section is no longer found.
sed 's/^## Loop$/## The Loop/' "$root4/.factory/FACTORY.md" >"$tmpdir/renamed.md"
cp "$tmpdir/renamed.md" "$root4/.factory/FACTORY.md"
out4="$tmpdir/out4"
if "$PYTHON" scripts/factory-site.py --repo-root "$root4" --out "$out4" --now "2026-11-11 12:00:00" >/dev/null; then
  if grep -q 'data-stage="feedback"' "$out4/index.html" \
     && ! grep -q "section not found in FACTORY.md" "$out4/index.html"; then
    echo "PASS  renamed FACTORY.md heading still renders the built-in loop"
    passed=$((passed + 1))
  else
    echo "FAIL  renamed FACTORY.md heading broke the About loop"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed on renamed FACTORY.md heading"
  failed=$((failed + 1))
fi

# ---- test 6: missing models.yaml key fails softly without FACTORY.md note ----
root5="$tmpdir/root5"
no_checks_yaml="$tmpdir/no-checks.yaml"
# A models.yaml that omits the `checks` key entirely.
"$PYTHON" - "$no_checks_yaml" <<'PY'
import sys
import yaml
with open("tests/site/fixtures/models.yaml") as f:
    d = yaml.safe_load(f)
d.pop("checks", None)
with open(sys.argv[1], "w") as f:
    yaml.safe_dump(d, f, sort_keys=False)
PY
make_root "$root5" tests/site/fixtures/FACTORY.md "$no_checks_yaml"
out5="$tmpdir/out5"
if "$PYTHON" scripts/factory-site.py --repo-root "$root5" --out "$out5" --now "2026-11-11 12:00:00" >/dev/null; then
  if grep -q 'id="how"' "$out5/index.html" \
     && ! grep -q "checks not found in models.yaml" "$out5/index.html" \
     && ! grep -q "section not found in FACTORY.md" "$out5/index.html"; then
    echo "PASS  missing models.yaml checks key still renders About"
    passed=$((passed + 1))
  else
    echo "FAIL  missing models.yaml checks key broke About or leaked a not-found note"
    grep -n "not found" "$out5/index.html" || true
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed on missing models.yaml key"
  failed=$((failed + 1))
fi

# ---- test 7: second render is byte-identical with pinned build time ----
out6a="$tmpdir/out6a"
out6b="$tmpdir/out6b"
if "$PYTHON" scripts/factory-site.py --repo-root "$root2" --out "$out6a" --now "2026-11-11 12:00:00" >/dev/null \
   && "$PYTHON" scripts/factory-site.py --repo-root "$root2" --out "$out6b" --now "2026-11-11 12:00:00" >/dev/null; then
  if diff -r "$out6a" "$out6b" >/dev/null; then
    echo "PASS  second render is byte-identical with pinned build time"
    passed=$((passed + 1))
  else
    echo "FAIL  second render is not byte-identical with pinned build time"
    diff -r "$out6a" "$out6b" || true
    failed=$((failed + 1))
  fi
else
  echo "FAIL  deterministic render failed to run"
  failed=$((failed + 1))
fi

# ---- test 8: financials and dbt content show a placeholder when data is missing ----
root7="$tmpdir/root7"
make_root "$root7" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
out7="$tmpdir/out7"
emptydata="$tmpdir/emptydata"
mkdir -p "$emptydata/marts"
if "$PYTHON" scripts/factory-site.py --repo-root "$root7" --data "$emptydata" --out "$out7" --now "2026-11-11 12:00:00" >/dev/null; then
  ok=1
  grep -q "This tab is not available yet" "$out7/financials.html" || ok=0
  grep -q "This tab is not available yet" "$out7/architecture.html" || ok=0
  if [ "$ok" = 1 ]; then
    echo "PASS  financials and dbt content show a placeholder when data is missing"
    passed=$((passed + 1))
  else
    echo "FAIL  placeholder not shown for missing financials or dbt data"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  placeholder render failed"
  failed=$((failed + 1))
fi

# ---- test 9: site HTML has no script src or remote CSS, and only GitHub/dbt links ----
ok8=1
# Fail loudly if a required tool is missing; never pass by default.
for t in grep sed; do
  if ! command -v "$t" >/dev/null 2>&1; then
    echo "FAIL  required tool '$t' is not installed"
    failed=$((failed + 1))
    exit 1
  fi
done
if grep -nE '<script[^>]*src=["'\'']https?:' site/*.html; then
  ok8=0
fi
if grep -n '<link[^>]*stylesheet[^>]*https\?://' site/*.html; then
  ok8=0
fi
# Any http(s) link must be to GitHub or dbt docs.
badlinks="$(grep -no 'https\?://[^"'"'"' >]*' site/*.html 2>/dev/null | \
  grep -Ev 'github\.com|docs\.getdbt\.com' || true)"
if [ -n "$badlinks" ]; then
  printf '%s\n' "$badlinks"
  ok8=0
fi
if [ "$ok8" = 1 ]; then
  echo "PASS  site HTML has no script src or remote CSS, and only GitHub or dbt-docs http(s) links"
  passed=$((passed + 1))
else
  echo "FAIL  site HTML contains a forbidden script/remote-CSS/non-docs link"
  failed=$((failed + 1))
fi

# ---- test 10: architecture tab has a loop <svg> and no literal ** markers ----
root9="$tmpdir/root9"
make_root "$root9" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
out9="$tmpdir/out9"
if "$PYTHON" scripts/factory-site.py --repo-root "$root9" --out "$out9" --now "2026-11-11 12:00:00" >/dev/null; then
  idx9="$out9/index.html"
  ok9=1
  grep -q "<svg" "$idx9" || ok9=0
  if grep -qF "**" "$idx9"; then
    ok9=0
  fi
  if [ "$ok9" = 1 ]; then
    echo "PASS  architecture tab has a loop <svg> and no literal ** markers"
    passed=$((passed + 1))
  else
    echo "FAIL  architecture tab missing <svg> or contains literal ** markers"
    grep -n "<svg\|\*\*" "$idx9" || true
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed for architecture svg check"
  failed=$((failed + 1))
fi

# ---- test 11: architecture tab has no hardcoded Michael / Grok Bot names ----
root10="$tmpdir/root10"
make_root "$root10" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
out10="$tmpdir/out10"
if "$PYTHON" scripts/factory-site.py --repo-root "$root10" --out "$out10" --now "2026-11-11 12:00:00" >/dev/null; then
  idx10="$out10/index.html"
  if ! grep -qF "Michael" "$idx10" && ! grep -qF "Grok Bot" "$idx10"; then
    echo "PASS  architecture tab has no hardcoded Michael or Grok Bot names"
    passed=$((passed + 1))
  else
    echo "FAIL  architecture tab still contains hardcoded owner or bot names"
    grep -n "Michael\|Grok Bot" "$idx10" || true
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed for repo-agnostic name check"
  failed=$((failed + 1))
fi

# ---- test 12: about loop has no literal ** and no legacy Roles table ----
if "$PYTHON" - "$idx10" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
if "**" in html:
    raise SystemExit("literal ** still present")
if 'data-stage="idea"' not in html or 'data-stage="feedback"' not in html:
    raise SystemExit("loop stages missing")
if "<h2>Roles</h2>" in html:
    raise SystemExit("legacy Roles table still on About")
PY
then
  echo "PASS  about loop has no literal ** and no legacy Roles table"
  passed=$((passed + 1))
else
  echo "FAIL  about loop still has literal ** or the legacy Roles table"
  failed=$((failed + 1))
fi

# ---- test 13: about has no routing-rules table and no double-escaped entities ----
root11="$tmpdir/root11"
make_root "$root11" .factory/FACTORY.md .factory/models.yaml
out11="$tmpdir/out11"
if "$PYTHON" scripts/factory-site.py --repo-root "$root11" --out "$out11" --now "2026-11-11 12:00:00" >/dev/null; then
  if "$PYTHON" - "$out11/index.html" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
if "Routing rules" in html:
    raise SystemExit("routing rules table still on About")
if "&amp;#x27;" in html or "&amp;quot;" in html or "&amp;apos;" in html:
    raise SystemExit("double-escaped entity")
if "Michael" in html or "Grok Bot" in html:
    raise SystemExit("personal name in About")
PY
  then
    echo "PASS  about has no routing table, double-escaped entities, or personal names"
    passed=$((passed + 1))
  else
    echo "FAIL  about still has a routing table, a double-escaped entity, or a personal name"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed for About copy check"
  failed=$((failed + 1))
fi

# ---- test 14: Model Efficiency and monthly CFO marts render from sample JSON ----
root_marts="$tmpdir/root-marts"
out_marts="$tmpdir/out-marts"
make_root "$root_marts" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
data_marts="$tmpdir/data-marts"
mkdir -p "$data_marts/marts"
"$PYTHON" scripts/factory-site-data.py \
  --source tests/site-data/sample-marts \
  --out "$data_marts/marts" >/dev/null
"$PYTHON" - "$data_marts/marts" <<'PY'
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
eff = [
    {
        "model": "deepseek-ai/DeepSeek-V4-Flash-0731",
        "harness": "cursor-cloud",
        "provider": "deepinfra",
        "run_count": 4,
        "pass_rate_pct": 75.0,
        "total_cost_usd": 0.42,
        "avg_cost_usd": 0.105,
        "cost_per_passed_run_usd": 0.14,
    }
]
cfo = [
    {
        "month_start": "2026-11-01",
        "distinct_issues": 3,
        "avg_cost_per_issue_usd": 0.166667,
        "pass_rate_pct": 80.0,
        "budget_used_pct": 5.0,
    }
]
(out / "mart_model_efficiency.json").write_text(json.dumps(eff, indent=2) + "\n", encoding="utf-8")
(out / "mart_monthly_cfo.json").write_text(json.dumps(cfo, indent=2) + "\n", encoding="utf-8")
PY
if "$PYTHON" scripts/factory-site.py --repo-root "$root_marts" --data "$data_marts" --out "$out_marts" --now "2026-11-11 12:00:00" >/dev/null; then
  ok14m=1
  fin="$out_marts/financials.html"
  grep -q 'id="model-efficiency-table"' "$fin" || ok14m=0
  grep -q "deepseek-ai/DeepSeek-V4-Flash-0731" "$fin" || ok14m=0
  grep -q '\$0.42' "$fin" || ok14m=0
  grep -q 'id="monthly-cfo-table"' "$fin" || ok14m=0
  grep -q "75.0%" "$fin" || ok14m=0
  if "$PYTHON" - "$fin" <<'PY'
import re, sys
html = open(sys.argv[1], encoding="utf-8").read()
me = re.search(r'id="model-efficiency-table".*?</table>', html, re.S)
if not me:
    raise SystemExit("model efficiency table missing")
headers = re.findall(r"<th>([^<]+)</th>", me.group(0).split("<tbody>")[0])
need = [
    "Model",
    "Harness",
    "Provider",
    "Runs",
    "Pass rate",
    "Total cost",
    "Avg cost",
    "Cost / passed run",
]
if headers != need:
    raise SystemExit("headers mismatch: %r" % headers)
cfo = re.search(r'id="monthly-cfo-table".*?</table>', html, re.S)
if not cfo:
    raise SystemExit("monthly cfo table missing")
if "2026-11-01" not in cfo.group(0) or "5.0%" not in cfo.group(0):
    raise SystemExit("monthly cfo values missing")
PY
  then
    :
  else
    ok14m=0
  fi
  if [ "$ok14m" = 1 ]; then
    echo "PASS  Model Efficiency and monthly CFO tables render expected columns and values"
    passed=$((passed + 1))
  else
    echo "FAIL  Model Efficiency or monthly CFO table missing expected content"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed for mart financials check"
  failed=$((failed + 1))
fi

# ---- test 15: dbt tab lists mart_model_efficiency and mart_monthly_cfo from manifest ----
root_dbt="$tmpdir/root-dbt"
out_dbt="$tmpdir/out-dbt"
make_root "$root_dbt" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
mkdir -p "$root_dbt/factory/dbt/target"
"$PYTHON" - "$root_dbt/factory/dbt/target/manifest.json" <<'PY'
import copy, json, sys
from pathlib import Path
src = Path("tests/site/fixtures/manifest.json")
manifest = json.loads(src.read_text(encoding="utf-8"))
nodes = manifest.setdefault("nodes", {})
template = next(iter(nodes.values()))
for name in ("mart_model_spend", "mart_period_spend"):
    node = copy.deepcopy(template)
    node["name"] = name
    node["unique_id"] = f"model.factory.{name}"
    node["original_file_path"] = f"models/marts/{name}.sql"
    node["path"] = f"marts/{name}.sql"
    node["fqn"] = ["factory", "marts", name]
    node["description"] = f"Mart model {name}."
    node.setdefault("depends_on", {})["nodes"] = ["model.factory.fct_agent_runs"]
    nodes[node["unique_id"]] = node
Path(sys.argv[1]).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
PY
mkdir -p "$tmpdir/emptydata/marts"
if "$PYTHON" scripts/factory-site.py --repo-root "$root_dbt" --out "$out_dbt" --data "$tmpdir/emptydata" --now "2026-11-11 12:00:00" >/dev/null; then
  dbt_html="$out_dbt/architecture.html"
  ok15=1
  grep -q "mart_model_spend" "$dbt_html" || ok15=0
  grep -q "mart_period_spend" "$dbt_html" || ok15=0
  grep -q 'id="model-mart_model_spend"' "$dbt_html" || ok15=0
  if [ "$ok15" = 1 ]; then
    echo "PASS  dbt tab catalog includes mart_model_spend and mart_period_spend"
    passed=$((passed + 1))
  else
    echo "FAIL  dbt tab missing CFO mart models in catalog/lineage"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed for dbt mart catalog check"
  failed=$((failed + 1))
fi

# ---- test 16: UX controls render on the offline sample site ----
ok14=1
for page in index.html financials.html architecture.html; do
  grep -qF 'id="theme-toggle"' "site/$page" || ok14=0
  grep -qF 'id="takeaway"' "site/$page" || ok14=0
  grep -qF "Quick takeaway" "site/$page" || ok14=0
  grep -qF 'id="alternatives"' "site/$page" || ok14=0
  grep -qF "Why this vs. alternatives" "site/$page" || ok14=0
done
grep -qF 'id="forecast"' site/financials.html || ok14=0
grep -qF 'data-fin-switch="forecast"' site/financials.html || ok14=0
grep -qF 'id="financials-export-work-type-csv"' site/financials.html || ok14=0
grep -qF 'class="copy-btn"' site/index.html || ok14=0
grep -qF 'id="try"' site/index.html || ok14=0
if [ "$ok14" = 1 ]; then
  echo "PASS  theme toggle, forecast toggle, CSV export, and copy buttons render"
  passed=$((passed + 1))
else
  echo "FAIL  UX controls missing from sample site HTML"
  failed=$((failed + 1))
fi
# (renumbered: UX controls are test 16 after mart tests 14–15)

# ---- test 17: legacy Active Factory Configuration card is gone from About ----
if ! grep -q 'id="active-factory-config"' "$idx10" \
   && grep -q 'id="how"' "$idx10" \
   && grep -q "How it works" "$idx10"; then
  echo "PASS  about replaced the Active Factory Configuration card"
  passed=$((passed + 1))
else
  echo "FAIL  legacy configuration card still on About, or the loop section is missing"
  failed=$((failed + 1))
fi

# ---- test 18: ten-stage loop, detail panel, and return arrow ----
ok18=1
grep -q 'id="loop-stage-detail"' "$idx10" || ok18=0
grep -q 'id="loop-return"' "$idx10" || ok18=0
grep -q 'aria-live="polite"' "$idx10" || ok18=0
grep -q 'data-stage="review"' "$idx10" || ok18=0
grep -q 'data-stage="ship"' "$idx10" || ok18=0
grep -q 'data-stage="feedback"' "$idx10" || ok18=0
if [ "$ok18" = 1 ]; then
  echo "PASS  about has the ten-stage loop, detail panel, and return arrow"
  passed=$((passed + 1))
else
  echo "FAIL  ten-stage loop controls missing from About"
  failed=$((failed + 1))
fi

# ---- test 19: primary nav is links with aria-current, plus a skip link ----
ok19=1
for page in index.html financials.html architecture.html; do
  grep -q 'aria-current="page"' "site/$page" || ok19=0
  grep -q 'href="#main"' "site/$page" || ok19=0
  grep -q 'aria-label="Primary"' "site/$page" || ok19=0
done
if [ "$ok19" = 1 ]; then
  echo "PASS  primary nav uses links, aria-current, and a skip link"
  passed=$((passed + 1))
else
  echo "FAIL  primary nav or skip link missing from one or more site pages"
  failed=$((failed + 1))
fi

# ---- test 20: print rules live in the shared stylesheet the pages link ----
ok20=1
grep -q '@media print' site/assets/base.css || ok20=0
for page in index.html financials.html architecture.html; do
  grep -q 'assets/base.css' "site/$page" || ok20=0
done
if [ "$ok20" = 1 ]; then
  echo "PASS  pages link a stylesheet that includes @media print rules"
  passed=$((passed + 1))
else
  echo "FAIL  @media print block missing from the shared stylesheet"
  failed=$((failed + 1))
fi

# ---- test 21: repo identity follows --repo, then env, and does not leak the other name ----
if "$PYTHON" - <<'PY'
import os, subprocess, tempfile
from pathlib import Path
import sys
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.identity import resolve_repo_identity

def check(identity, owner, name, source):
    assert identity["owner"] == owner, identity
    assert identity["name"] == name, identity
    assert identity["source"] == source, identity

env = {"GITHUB_REPOSITORY": "acme/widgets", "FACTORY_SITE_REPO": "other/name"}
check(resolve_repo_identity(".", cli_repo="cli/wins", env=env), "cli", "wins", "cli")
check(resolve_repo_identity(".", env=env), "other", "name", "FACTORY_SITE_REPO")
check(resolve_repo_identity(".", env={"GITHUB_REPOSITORY": "acme/widgets"}), "acme", "widgets", "GITHUB_REPOSITORY")
check(resolve_repo_identity(".", env={"GITHUB_REPOSITORY": "git@github.com:octo/ssh.git"}), "octo", "ssh", "GITHUB_REPOSITORY")

tmpdir = tempfile.mkdtemp()
subprocess.check_call(["git", "init", "-q", tmpdir])
subprocess.check_call(["git", "-C", tmpdir, "remote", "add", "origin", "https://github.com/octo/hello.git"])
check(resolve_repo_identity(tmpdir, env={}), "octo", "hello", "git")
subprocess.check_call(["git", "-C", tmpdir, "remote", "set-url", "origin", "git@github.com:octo/ssh.git"])
check(resolve_repo_identity(tmpdir, env={}), "octo", "ssh", "git")

plain = tempfile.mkdtemp(prefix="widget-repo-")
# A directory outside any checkout falls through to its name.
assert resolve_repo_identity(plain, env={})["source"] == "directory"
assert resolve_repo_identity(plain, env={})["name"] == Path(plain).name
assert resolve_repo_identity("/", env={})["source"] in ("directory", "git", "fallback")
PY
then
  echo "PASS  repo identity resolves cli, env, git remote, then directory name"
  passed=$((passed + 1))
else
  echo "FAIL  repo identity resolution"
  failed=$((failed + 1))
fi

# ---- test 22: three GITHUB_REPOSITORY values change the brand and not the other names ----
id_out="$tmpdir/identity-out"
make_root "$tmpdir/idroot" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
ok22=1
GITHUB_REPOSITORY=acme/widgets "$PYTHON" scripts/factory-site.py \
  --repo-root "$tmpdir/idroot" --out "$id_out/widgets" --now "2026-11-11 12:00:00" >/dev/null
GITHUB_REPOSITORY=Data-Science-Link/software_factory_template "$PYTHON" scripts/factory-site.py \
  --repo-root "$tmpdir/idroot" --out "$id_out/template" --now "2026-11-11 12:00:00" >/dev/null
env -u GITHUB_REPOSITORY -u FACTORY_SITE_REPO "$PYTHON" scripts/factory-site.py \
  --repo-root "$tmpdir/idroot" --out "$id_out/empty" --now "2026-11-11 12:00:00" >/dev/null
if ! "$PYTHON" - "$id_out" <<'PY'
import re, sys
from pathlib import Path
out = Path(sys.argv[1])

def brand(html):
    match = re.search(r'class="brand"(.*?)</div>', html, re.S)
    return match.group(1) if match else ""

def title(html):
    match = re.search(r"<title>(.*?)</title>", html)
    return match.group(1) if match else ""

widgets = (out / "widgets" / "index.html").read_text(encoding="utf-8")
template = (out / "template" / "index.html").read_text(encoding="utf-8")
empty = (out / "empty" / "index.html").read_text(encoding="utf-8")
if "widgets" not in brand(widgets) or "acme/" not in brand(widgets):
    raise SystemExit("widgets brand missing")
if "software_factory_template" in brand(widgets) or "Data-Science-Link" in brand(widgets):
    raise SystemExit("widgets brand leaked another repo")
if "About · widgets · factory dashboard" not in title(widgets):
    raise SystemExit("widgets title: %s" % title(widgets))
if "software_factory_template" not in brand(template) or "Data-Science-Link/" not in brand(template):
    raise SystemExit("template brand missing")
if "widgets" in brand(template):
    raise SystemExit("template brand leaked widgets")
if "widgets" in brand(empty) or "acme/" in brand(empty):
    raise SystemExit("empty GITHUB_REPOSITORY still shows acme/widgets")
PY
then
  ok22=0
fi
if [ "$ok22" = 1 ]; then
  echo "PASS  three GITHUB_REPOSITORY values set the brand and title"
  passed=$((passed + 1))
else
  echo "FAIL  repo name was not applied to the brand and title"
  failed=$((failed + 1))
fi

# ---- test 23: old URLs redirect and the target anchors exist ----
ok23=1
grep -q 'url=financials.html#forecast' site/backlog.html || ok23=0
grep -q 'url=architecture.html#dbt' site/dbt.html || ok23=0
grep -q 'noindex' site/backlog.html || ok23=0
grep -q 'id="forecast"' site/financials.html || ok23=0
grep -q 'id="dbt"' site/architecture.html || ok23=0
if grep -R -E 'href="(\.factory/|ADOPTING\.md|docs/SETUP\.md)"' site/*.html >/dev/null; then
  ok23=0
fi
if [ "$ok23" = 1 ]; then
  echo "PASS  backlog and dbt redirect, and method links are absolute"
  passed=$((passed + 1))
else
  echo "FAIL  redirects or method-doc links are wrong"
  failed=$((failed + 1))
fi

# ---- test 23b: default build has no <base> (artifact-only / project Pages safe) ----
if bash scripts/factory-site-build.sh --sample >/dev/null 2>&1 \
  && ! grep -q '<base href=' site/index.html; then
  if "$PYTHON" scripts/factory-site-smoke.py site >/dev/null 2>&1; then
    echo "PASS  sample build without base path passes smoke"
    passed=$((passed + 1))
  else
    echo "FAIL  sample build without base path smoke"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  sample build should not emit <base>"
  failed=$((failed + 1))
fi

# ---- test 23c: opt-in FACTORY_SITE_BASE_PATH still emits <base> ----
if FACTORY_SITE_BASE_PATH=/factory/ bash scripts/factory-site-build.sh --sample >/dev/null 2>&1 \
  && grep -q '<base href="/factory/">' site/index.html; then
  echo "PASS  opt-in /factory/ base path emits base tag"
  passed=$((passed + 1))
else
  echo "FAIL  opt-in /factory/ base path"
  failed=$((failed + 1))
fi

# ---- test 24: two pinned builds are byte-identical, including redirects ----
if "$PYTHON" scripts/factory-site.py --repo-root "$root2" --out "$tmpdir/det-a" --now "2026-11-11 12:00:00" >/dev/null \
   && "$PYTHON" scripts/factory-site.py --repo-root "$root2" --out "$tmpdir/det-b" --now "2026-11-11 12:00:00" >/dev/null \
   && diff -r "$tmpdir/det-a" "$tmpdir/det-b" >/dev/null; then
  echo "PASS  two pinned builds are byte-identical"
  passed=$((passed + 1))
else
  echo "FAIL  two pinned builds differ"
  failed=$((failed + 1))
fi

# ---- test 25: no package module exceeds 600 lines, and shared components escape text ----
if "$PYTHON" - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, "scripts/factory-site-lib")
from factory_site import components
root = Path("scripts/factory-site-lib/factory_site")
for path in root.rglob("*.py"):
    count = len(path.read_text(encoding="utf-8").splitlines())
    if count > 600:
        raise SystemExit("%s has %d lines" % (path, count))
card = components.card("<script>", "ok")
if "<script>" in card or "&lt;script&gt;" not in card:
    raise SystemExit("card did not escape the title")
for name in ("stat", "pill", "section", "data_table", "empty_state", "sample_badge",
             "callout", "svg_figure", "copy_snippet", "progress_bar",
             "takeaway", "compare_card", "compare_grid"):
    if not hasattr(components, name):
        raise SystemExit("missing component %s" % name)
badge = components.sample_badge()
if "Sample data" not in badge:
    raise SystemExit("sample badge text")
tokens = Path("scripts/factory-site-lib/factory_site/assets/tokens.css").read_text(encoding="utf-8")
for token in ("--bg", "--surface", "--text", "--muted", "--accent", "--ok", "--warn", "--bad", "--c1", "--c6",
              "--fs-hero", "--s1", "--s8", "--r-card", "--font-sans"):
    if token not in tokens:
        raise SystemExit("missing token %s" % token)
PY
then
  echo "PASS  modules stay within 600 lines and shared components exist"
  passed=$((passed + 1))
else
  echo "FAIL  module line cap or shared components"
  failed=$((failed + 1))
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
