#!/usr/bin/env bash
# Offline tests for scripts/factory-reusable-check.py (Refs #156, #178, #182).
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
if ! "$PYTHON" -c "import yaml" 2>/dev/null; then
  echo "FAIL  PyYAML missing; install: pip install -r requirements-factory.txt" >&2
  exit 1
fi

PY=("$PYTHON" scripts/factory-reusable-check.py)
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

# ---- live docs: must pass under --strict ----
set +e
out="$("${PY[@]}" --strict --json 2>&1)"
rc=$?
set -e
if [ "$rc" -eq 0 ] && echo "$out" | "$PYTHON" -c "
import json, sys
d = json.load(sys.stdin)
assert d.get('ok') is True, d.get('summary')
assert d['summary']['fail'] == 0, d['summary']
"; then
  ok "live docs/reusable-workflows pass --strict"
else
  bad "live docs --strict"
  echo "$out" | head -40
fi

# ---- deterministic JSON (sorted keys at top level) ----
a="$("${PY[@]}" --json 2>/dev/null)"
b="$("${PY[@]}" --json 2>/dev/null)"
if [ "$a" = "$b" ]; then
  ok "live --json output is deterministic"
else
  bad "live --json deterministic"
fi

# ---- synthetic failure fixtures ----
fail_root="$tmpdir/fail-contract"
mkdir -p "$fail_root/callers"

cat >"$fail_root/reusable-demo.yml" <<'YML'
name: reusable-demo
on:
  workflow_call:
    inputs:
      factory_ref:
        type: string
        required: true
    secrets:
      DEMO_SECRET:
        required: true
permissions:
  contents: read
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
YML

cat >"$fail_root/callers/demo.yml" <<'YML'
name: demo-caller
on:
  workflow_dispatch:
permissions: write-all
jobs:
  call:
    uses: Data-Science-Link/software_factory_template/.github/workflows/reusable-demo.yml@v0.1.0
    secrets:
      WRONG_SECRET: ${{ secrets.DEMO_SECRET }}
    with:
      factory_ref: v0.1.0
      unknown_input: oops
YML

set +e
out="$("${PY[@]}" --dir "$fail_root" --json 2>&1)"
rc=$?
set -e
fail_count="$(echo "$out" | "$PYTHON" -c "import json,sys; print(json.load(sys.stdin)['summary']['fail'])")"
if [ "$rc" -eq 1 ] && [ "${fail_count:-0}" -ge 6 ]; then
  ok "fixtures report contract failures ($fail_count fails)"
else
  bad "fixture failures (rc=$rc fail_count=${fail_count:-?})"
  echo "$out"
fi

echo "$out" | "$PYTHON" -c "
import json, sys
codes = {f['check'] for f in json.load(sys.stdin)['findings'] if f['status'] == 'fail'}
need = {'action_pin', 'caller_input', 'caller_org_leak', 'caller_permissions', 'caller_secret'}
miss = need - codes
if miss:
    print('missing fail checks:', miss, file=sys.stderr)
    sys.exit(1)
" && ok "fixtures hit expected failure checks" || bad "fixture failure check codes"

# missing paired reusable
missing_root="$tmpdir/missing-reusable"
mkdir -p "$missing_root/callers"
cat >"$missing_root/callers/orphan.yml" <<'YML'
name: orphan
on:
  workflow_dispatch:
permissions: {}
jobs:
  call:
    uses: YOUR_ORG/software_factory_template/.github/workflows/reusable-orphan.yml@v0.1.0
    secrets: inherit
    with:
      factory_ref: v0.1.0
YML

set +e
out="$("${PY[@]}" --dir "$missing_root" --json 2>&1)"
rc=$?
set -e
if [ "$rc" -eq 1 ] && echo "$out" | "$PYTHON" -c "
import json, sys
d = json.load(sys.stdin)
assert any(f['check']=='caller_pair' and f['status']=='fail' for f in d['findings'])
"; then
  ok "missing paired reusable file fails"
else
  bad "missing paired reusable (rc=$rc)"
  echo "$out"
fi

# caller job permissions: union from reusable jobs must be granted on the calling job
perm_root="$tmpdir/perm-drift"
mkdir -p "$perm_root/callers"
cat >"$perm_root/reusable-pages.yml" <<'YML'
name: reusable-pages
on:
  workflow_call:
    inputs:
      factory_ref:
        type: string
        required: true
permissions: {}
jobs:
  build:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pages: write
      id-token: write
    steps:
      - run: echo build
YML
cat >"$perm_root/callers/pages.yml" <<'YML'
name: pages-caller
on:
  workflow_dispatch:
permissions: {}
jobs:
  call:
    uses: YOUR_ORG/software_factory_template/.github/workflows/reusable-pages.yml@v0.1.5
    secrets: inherit
    with:
      factory_ref: v0.1.5
YML

set +e
out="$("${PY[@]}" --dir "$perm_root" --json 2>&1)"
rc=$?
set -e
if [ "$rc" -eq 1 ] && echo "$out" | "$PYTHON" -c "
import json, sys
d = json.load(sys.stdin)
assert any(
    f['check'] == 'caller_job_permissions' and f['status'] == 'fail'
    for f in d['findings']
), d['findings']
"; then
  ok "missing caller job permissions fails caller_job_permissions"
else
  bad "caller_job_permissions drift (rc=$rc)"
  echo "$out" | head -30
fi

# duplicate top-level concurrency with paired reusable (workflow_call deadlock)
conc_root="$tmpdir/concurrency-dup"
mkdir -p "$conc_root/callers"
cat >"$conc_root/reusable-site.yml" <<'YML'
name: reusable-site
on:
  workflow_call:
    inputs:
      factory_ref:
        type: string
        required: true
permissions: {}
concurrency:
  group: factory-site-${{ github.ref }}
  cancel-in-progress: false
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - run: echo ok
YML
cat >"$conc_root/callers/site.yml" <<'YML'
name: site-caller
on:
  workflow_dispatch:
permissions: {}
concurrency:
  group: factory-site-${{ github.ref }}
  cancel-in-progress: false
jobs:
  call:
    permissions:
      contents: read
    uses: YOUR_ORG/software_factory_template/.github/workflows/reusable-site.yml@v0.1.5
    secrets: inherit
    with:
      factory_ref: v0.1.5
YML

set +e
out="$("${PY[@]}" --dir "$conc_root" --json 2>&1)"
rc=$?
set -e
if [ "$rc" -eq 1 ] && echo "$out" | "$PYTHON" -c "
import json, sys
d = json.load(sys.stdin)
assert any(
    f['check'] == 'caller_concurrency' and f['status'] == 'fail'
    for f in d['findings']
), d['findings']
"; then
  ok "duplicate caller/reusable top-level concurrency fails caller_concurrency"
else
  bad "caller_concurrency dup (rc=$rc)"
  echo "$out" | head -30
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi