#!/usr/bin/env bash
# Tests for scripts/factory-site-deploy-mode.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
SCRIPT="$ROOT/scripts/factory-site-deploy-mode.sh"
passed=0
failed=0

ok() { echo "  ok: $1"; passed=$((passed + 1)); }
bad() { echo "  FAIL: $1"; failed=$((failed + 1)); }

tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

mkdir -p "$tmpdir/empty/.github/workflows"

mkdir -p "$tmpdir/with-pages/.github/workflows"
cat >"$tmpdir/with-pages/.github/workflows/pages.yml" <<'YML'
jobs:
  deploy:
    steps:
      - uses: actions/deploy-pages@368f82528645a54fb793d4d04e342629a3f51346
YML
cat >"$tmpdir/with-pages/.github/workflows/factory-site.yml" <<'YML'
name: factory-site
YML

parse_kv() {
  "$SCRIPT" "$@" | while IFS='=' read -r k v; do
    printf '%s=%s\n' "$k" "$v"
  done
}

out="$(parse_kv --workflows-dir "$tmpdir/empty/.github/workflows" --deploy-mode auto --deploy-pages true)"
if echo "$out" | grep -q '^resolved=standalone$' \
  && echo "$out" | grep -q '^pages_deploy=true$' \
  && echo "$out" | grep -q '^base_path=$'; then
  ok "auto + no other pages workflow -> standalone"
else
  bad "auto + no other pages workflow -> standalone"
  echo "$out"
fi

out="$(parse_kv --workflows-dir "$tmpdir/with-pages/.github/workflows" --deploy-mode auto --deploy-pages true)"
if echo "$out" | grep -q '^resolved=artifact-only$' \
  && echo "$out" | grep -q '^pages_deploy=false$' \
  && echo "$out" | grep -q '^base_path=$'; then
  ok "auto + other deploy-pages workflow -> artifact-only (no default base path)"
else
  bad "auto + other deploy-pages workflow -> artifact-only (no default base path)"
  echo "$out"
fi

out="$(parse_kv --workflows-dir "$tmpdir/with-pages/.github/workflows" --deploy-mode auto --deploy-pages false)"
if echo "$out" | grep -q '^resolved=artifact-only$'; then
  ok "deploy_pages false forces artifact-only in auto"
else
  bad "deploy_pages false forces artifact-only in auto"
  echo "$out"
fi

out="$(parse_kv --workflows-dir "$tmpdir/with-pages/.github/workflows" --deploy-mode standalone --deploy-pages false)"
if echo "$out" | grep -q '^resolved=standalone$'; then
  ok "explicit standalone ignores deploy_pages false"
else
  bad "explicit standalone ignores deploy_pages false"
  echo "$out"
fi

# merge script smoke
sample_site="$tmpdir/bundle"
mkdir -p "$sample_site/assets"
echo html >"$sample_site/index.html"
dest="$tmpdir/pages-root"
bash scripts/factory-merge-pages-bundle.sh "$sample_site" "$dest"
if [ -f "$dest/factory/index.html" ]; then
  ok "factory-merge-pages-bundle copies under factory/"
else
  bad "factory-merge-pages-bundle copies under factory/"
fi

echo ""
echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]