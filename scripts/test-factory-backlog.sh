#!/usr/bin/env bash
# Test scripts/factory-backlog.py and the Backlog tab rendered by
# scripts/factory-site.py. Runs entirely offline from the committed fixture
# tests/site/fixtures/issues.json; never invokes gh, scripts/factory-collect-runs.py,
# or any network.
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

backlog="$tmpdir/backlog.json"
if ! "$PYTHON" scripts/factory-backlog.py \
  --from-json tests/site/fixtures/issues.json \
  --out "$backlog"; then
  echo "FAIL  factory-backlog.py did not run on the fixture"
  exit 1
fi

# ---- test 1: JSON counts by priority and risk match the hand count ----
if "$PYTHON" - "$backlog" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
prio = {"high": 0, "low": 0, "none": 0}
risk = {}
for i in items:
    prio[i["priority"]] += 1
    risk[i["risk"]] = risk.get(i["risk"], 0) + 1
if items[0]["number"] == 4 or any(i["number"] == 4 for i in items):
    raise SystemExit("pull request not excluded")
if prio != {"high": 2, "low": 1, "none": 1}:
    raise SystemExit("priority counts mismatch: %r" % prio)
if risk != {"high": 1, "medium": 1, "low": 1, "unlabeled": 1}:
    raise SystemExit("risk counts mismatch: %r" % risk)
PY
then
  echo "PASS  backlog JSON counts by priority and risk match the hand count"
  passed=$((passed + 1))
else
  echo "FAIL  backlog JSON counts by priority and risk do not match the hand count"
  failed=$((failed + 1))
fi

# ---- test 2: every issue output includes a title (no --titles switch) ----
if "$PYTHON" - "$backlog" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
for i in items:
    if "title" not in i or not i["title"]:
        raise SystemExit("issue %s missing title" % i.get("number"))
if not items:
    raise SystemExit("fixture produced no issues")
PY
then
  echo "PASS  every issue output includes a title (no --titles switch)"
  passed=$((passed + 1))
else
  echo "FAIL  an issue output is missing a title"
  failed=$((failed + 1))
fi

# ---- test 3: pull requests are excluded from the fixture result ----
if ! "$PYTHON" - "$backlog" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
nums = [i.get("number") for i in items]
if 4 in nums:
    raise SystemExit("pull request #4 not excluded")
if len(nums) != 4:
    raise SystemExit("expected 4 issues after PR exclusion, got %r" % nums)
PY
then
  echo "FAIL  pull requests were not excluded"
  failed=$((failed + 1))
else
  echo "PASS  pull requests are excluded from the fixture result"
  passed=$((passed + 1))
fi

# ---- test 4: an issue with no labels normalizes to priority none / risk unlabeled / status open ----
if "$PYTHON" - "$backlog" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
nolabel = [i for i in items if i["number"] == 3]
if not nolabel:
    raise SystemExit("no-label issue #3 not found")
i = nolabel[0]
if i["priority"] != "none" or i["risk"] != "unlabeled" or i["status"] != "open":
    raise SystemExit("no-label issue normalized wrong: %r" % i)
PY
then
  echo "PASS  an issue with no labels normalizes to priority none / risk unlabeled / status open"
  passed=$((passed + 1))
else
  echo "FAIL  no-label issue did not normalize correctly"
  failed=$((failed + 1))
fi

# ---- test 5: two priority: labels take the higher one ----
if "$PYTHON" - "$backlog" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
two = [i for i in items if i["number"] == 2]
if not two:
    raise SystemExit("two-priority issue #2 not found")
if two[0]["priority"] != "high":
    raise SystemExit("issue #2 should take the higher priority (high), got %r" % two[0]["priority"])
PY
then
  echo "PASS  two priority: labels take the higher one"
  passed=$((passed + 1))
else
  echo "FAIL  two priority: labels did not take the higher one"
  failed=$((failed + 1))
fi

# Build the render fixtures into a temp repo-root.
make_root() {
  local root="$1" fact="$2" models="$3"
  mkdir -p "$root/.factory" "$root/site-data"
  cp "$fact" "$root/.factory/FACTORY.md"
  cp "$models" "$root/.factory/models.yaml"
}

root="$tmpdir/root"
make_root "$root" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
cp "$backlog" "$root/site-data/backlog.json"
out="$tmpdir/out"
if ! "$PYTHON" scripts/factory-site.py --repo-root "$root" --data "$root/site-data" \
  --out "$out" --now "2026-11-11 12:00:00" >/dev/null; then
  echo "FAIL  renderer crashed while building the Backlog tab"
  exit 1
fi
page="$out/financials.html"

# ---- test 6: a title with HTML is html.escape-d (no raw <script>) ----
if ! grep -qF "<script>alert(1)</script>" "$page" \
   && grep -qF "&lt;script&gt;alert(1)&lt;/script&gt;" "$page"; then
  echo "PASS  a title with HTML is html.escape-d in the rendered table (no raw <script>)"
  passed=$((passed + 1))
else
  echo "FAIL  a title with HTML was not escaped in the rendered table"
  grep -n "script\|alert" "$page" || true
  failed=$((failed + 1))
fi

# ---- test 7: forecast section links issues and shows epic progress ----
if "$PYTHON" - "$page" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
start = html.find('id="forecast"')
if start < 0:
    raise SystemExit("forecast anchor missing")
html = html[start:]
if "This tab is not available yet" in html:
    raise SystemExit("placeholder shown instead of the forecast")
for href in (
    "https://github.com/example/factory/issues/2",
    "https://github.com/example/factory/issues/5",
):
    if href not in html:
        raise SystemExit("missing %s" % href)
if "2/5 done" not in html:
    raise SystemExit("epic progress missing")
if "target default" not in html and "history median" not in html:
    raise SystemExit("estimate basis missing")
PY
then
  echo "PASS  the forecast section links issues and shows epic progress"
  passed=$((passed + 1))
else
  echo "FAIL  the forecast section did not render the expected content"
  failed=$((failed + 1))
fi

# ---- test 8: the render is deterministic with a pinned build time ----
out2="$tmpdir/out2"
if "$PYTHON" scripts/factory-site.py --repo-root "$root" --data "$root/site-data" \
  --out "$out2" --now "2026-11-11 12:00:00" >/dev/null \
  && diff "$out/financials.html" "$out2/financials.html" >/dev/null; then
  echo "PASS  the render is deterministic with a pinned build time"
  passed=$((passed + 1))
else
  echo "FAIL  the render is not deterministic with a pinned build time"
  diff "$out/financials.html" "$out2/financials.html" || true
  failed=$((failed + 1))
fi

# ---- test 9: an empty issues list renders the tab with zero counts, not the placeholder ----
empty="$tmpdir/empty.json"
printf '[]\n' > "$empty"
root2="$tmpdir/root2"
make_root "$root2" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
cp "$empty" "$root2/site-data/backlog.json"
out3="$tmpdir/out3"
if "$PYTHON" scripts/factory-site.py --repo-root "$root2" --data "$root2/site-data" \
  --out "$out3" --now "2026-11-11 12:00:00" >/dev/null; then
  page3="$out3/financials.html"
  forecast3="$(sed -n '/id="forecast"/,$p' "$page3")"
  if printf '%s\n' "$forecast3" | grep -q "This tab is not available yet"; then
    echo "FAIL  empty issues list rendered the placeholder instead of the forecast"
    failed=$((failed + 1))
  elif printf '%s\n' "$forecast3" | grep -q "Nothing is selected for the factory yet"; then
    echo "PASS  an empty issues list renders the forecast empty state, not the placeholder"
    passed=$((passed + 1))
  else
    echo "FAIL  empty issues list did not render the forecast empty state"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  renderer crashed on an empty issues list"
  failed=$((failed + 1))
fi

# ---- test 10: unlabeled count on the forecast health line ----
if "$PYTHON" - "$page" <<'PY'
import sys
html = open(sys.argv[1], encoding="utf-8").read()
if "1 unlabeled" not in html:
    raise SystemExit("unlabeled count missing")
PY
then
  echo "PASS  forecast health line counts unlabeled issues"
  passed=$((passed + 1))
else
  echo "FAIL  forecast health line did not count unlabeled issues"
  failed=$((failed + 1))
fi

# ---- test 11: fully labeled fixture omits the unlabeled notice and card ----
labeled="$tmpdir/labeled.json"
"$PYTHON" - "$labeled" <<'PY'
import json, sys
items = [
    {
        "number": 10,
        "title": "Labeled issue A",
        "url": "https://github.com/example/factory/issues/10",
        "createdAt": "2026-11-01T10:00:00Z",
        "updatedAt": "2026-11-10T09:00:00Z",
        "priority": "high",
        "risk": "high",
        "status": "open",
    },
    {
        "number": 11,
        "title": "Labeled issue B",
        "url": "https://github.com/example/factory/issues/11",
        "createdAt": "2026-11-02T11:00:00Z",
        "updatedAt": "2026-11-11T08:30:00Z",
        "priority": "low",
        "risk": "low",
        "status": "open",
    },
]
with open(sys.argv[1], "w", encoding="utf-8") as fh:
    json.dump(items, fh, indent=2)
    fh.write("\n")
PY
root4="$tmpdir/root-labeled"
make_root "$root4" tests/site/fixtures/FACTORY.md tests/site/fixtures/models.yaml
cp "$labeled" "$root4/site-data/backlog.json"
out4="$tmpdir/out-labeled"
if "$PYTHON" scripts/factory-site.py --repo-root "$root4" --data "$root4/site-data" \
  --out "$out4" --now "2026-11-11 12:00:00" >/dev/null; then
  page4="$out4/financials.html"
  if grep -q "unlabeled" "$page4"; then
    echo "FAIL  fully labeled backlog still shows an unlabeled count"
    failed=$((failed + 1))
  else
    echo "PASS  fully labeled backlog omits the unlabeled count"
    passed=$((passed + 1))
  fi
else
  echo "FAIL  renderer crashed on fully labeled backlog fixture"
  failed=$((failed + 1))
fi

# ---- test 12: malformed fixture JSON exits with ERROR on stderr, no traceback ----
printf '{not-json' >"$tmpdir/bad-backlog.json"
set +e
"$PYTHON" scripts/factory-backlog.py --from-json "$tmpdir/bad-backlog.json" \
  --out "$tmpdir/bad-out.json" 2>"$tmpdir/bad-backlog.err"
bad_rc=$?
set -e
if [ "$bad_rc" -ne 0 ] \
  && grep -q '^ERROR:' "$tmpdir/bad-backlog.err" \
  && ! grep -q Traceback "$tmpdir/bad-backlog.err"; then
  echo "PASS  malformed fixture JSON exits cleanly (ERROR on stderr, no traceback)"
  passed=$((passed + 1))
else
  echo "FAIL  malformed fixture JSON (rc=$bad_rc)"
  cat "$tmpdir/bad-backlog.err" || true
  failed=$((failed + 1))
fi

# ---- test 13: non-UTF-8 fixture rejected cleanly ----
printf '\xff\xfe' >"$tmpdir/noutf8-backlog.json"
set +e
"$PYTHON" scripts/factory-backlog.py --from-json "$tmpdir/noutf8-backlog.json" \
  --out "$tmpdir/noutf8-out.json" 2>"$tmpdir/noutf8.err"
utf8_rc=$?
set -e
if [ "$utf8_rc" -ne 0 ] \
  && grep -q '^ERROR:' "$tmpdir/noutf8.err" \
  && ! grep -q Traceback "$tmpdir/noutf8.err"; then
  echo "PASS  non-UTF-8 fixture rejected cleanly"
  passed=$((passed + 1))
else
  echo "FAIL  non-UTF-8 fixture (rc=$utf8_rc)"
  failed=$((failed + 1))
fi

# ---- test 14: top-level JSON object (not array) is rejected ----
printf '{"issues":[]}\n' >"$tmpdir/not-array.json"
set +e
"$PYTHON" scripts/factory-backlog.py --from-json "$tmpdir/not-array.json" \
  --out "$tmpdir/not-array-out.json" 2>"$tmpdir/not-array.err"
na_rc=$?
set -e
if [ "$na_rc" -ne 0 ] && grep -q 'must be a JSON array' "$tmpdir/not-array.err"; then
  echo "PASS  fixture root must be a JSON array"
  passed=$((passed + 1))
else
  echo "FAIL  non-array fixture root (rc=$na_rc)"
  failed=$((failed + 1))
fi

# ---- test 15: edge fixture (unicode, duplicate labels, missing labels) ----
edge_out="$tmpdir/edge-backlog.json"
if "$PYTHON" scripts/factory-backlog.py \
  --from-json tests/edge-cases/backlog-edge.json \
  --out "$edge_out" >/dev/null; then
  if "$PYTHON" - "$edge_out" <<'PY'
import json, sys
items = json.load(open(sys.argv[1], encoding="utf-8"))
assert len(items) == 2
u = next(i for i in items if i["number"] == 9001)
assert u["priority"] == "high" and u["risk"] == "medium"
n = next(i for i in items if i["number"] == 9002)
assert n["priority"] == "none" and n["risk"] == "unlabeled"
PY
  then
    echo "PASS  edge fixture normalizes unicode titles and label edge cases"
    passed=$((passed + 1))
  else
    echo "FAIL  edge fixture normalization"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  edge fixture backlog run"
  failed=$((failed + 1))
fi

# ---- test 16: epic with non-numeric subIssuesSummary does not traceback ----
"$PYTHON" - "$tmpdir/epic-bad-summary.json" <<'PY'
import json, sys
path = sys.argv[1]
json.dump([
    {
        "number": 88,
        "title": "Epic bad summary",
        "labels": [{"name": "epic"}],
        "subIssuesSummary": {"done": "n/a", "total": -3},
        "createdAt": "2026-01-01T00:00:00Z",
        "updatedAt": "2026-01-02T00:00:00Z",
        "url": "https://github.com/example/factory/issues/88",
    }
], open(path, "w", encoding="utf-8"), indent=2)
PY
epic_out="$tmpdir/epic-bad-out.json"
set +e
"$PYTHON" scripts/factory-backlog.py --from-json "$tmpdir/epic-bad-summary.json" \
  --out "$epic_out" 2>"$tmpdir/epic-bad.err"
epic_rc=$?
set -e
if [ "$epic_rc" -eq 0 ] && ! grep -q Traceback "$tmpdir/epic-bad.err"; then
  if "$PYTHON" - "$epic_out" <<'PY'
import json, sys
row = json.load(open(sys.argv[1], encoding="utf-8"))[0]
assert row["number"] == 88
assert row["done"] == 0 and row["total"] == 0
PY
  then
    echo "PASS  epic with invalid subIssuesSummary counts falls back to 0/0"
    passed=$((passed + 1))
  else
    echo "FAIL  epic bad summary output"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  epic bad summary (rc=$epic_rc)"
  cat "$tmpdir/epic-bad.err" || true
  failed=$((failed + 1))
fi

# ---- test 17: output JSON is deterministic and uses sort_keys on each object ----
"$PYTHON" scripts/factory-backlog.py \
  --from-json tests/site/fixtures/issues.json \
  --out "$tmpdir/det-a.json" >/dev/null
"$PYTHON" scripts/factory-backlog.py \
  --from-json tests/site/fixtures/issues.json \
  --out "$tmpdir/det-b.json" >/dev/null
if cmp -s "$tmpdir/det-a.json" "$tmpdir/det-b.json"; then
  if "$PYTHON" - "$tmpdir/det-a.json" <<'PY'
import json, sys
raw = open(sys.argv[1], encoding="utf-8").read()
items = json.loads(raw)
if not items:
    raise SystemExit("no items")
keys = list(items[0].keys())
if keys != sorted(keys):
    raise SystemExit("output object keys not sorted: %r" % keys)
PY
  then
    echo "PASS  backlog JSON output is byte-identical across runs with sorted keys"
    passed=$((passed + 1))
  else
    echo "FAIL  backlog output keys not sorted"
    failed=$((failed + 1))
  fi
else
  echo "FAIL  backlog JSON output is not deterministic across runs"
  failed=$((failed + 1))
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
