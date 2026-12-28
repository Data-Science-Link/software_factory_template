#!/usr/bin/env bash
# Product-repo regression: collect-runs must work when .factory/schemas is absent.
# Covers reusable-factory-site staging and template-checkout schema fallback.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

PYTHON="${FACTORY_PYTHON:-python3}"
ROOT="$(pwd)"

if ! "$PYTHON" -c "import jsonschema" 2>/dev/null; then
  echo "ERROR: jsonschema is not installed (required for run-record validation)." >&2
  echo "Install factory requirements, then re-run:" >&2
  echo "  pip install -r requirements-factory.txt" >&2
  echo "  bash scripts/test-factory-collect-runs-product-schema.sh" >&2
  exit 1
fi

passed=0
failed=0

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

pass() {
  echo "PASS  $1"
  passed=$((passed + 1))
}

fail() {
  echo "FAIL  $1"
  failed=$((failed + 1))
}

install_product_scripts() {
  local dest="$1"
  mkdir -p "$dest/scripts"
  cp -a "$ROOT/scripts/factory-collect-runs.py" "$dest/scripts/"
  cp -a "$ROOT/scripts/factory-validate-run.py" "$dest/scripts/"
}

# ---- template repo still validates from its own schema ----
if "$PYTHON" scripts/factory-collect-runs.py \
  --from-json tests/collect-runs/comments.json \
  --out "$tmp/template-runs" >/dev/null \
  && [ -f "$tmp/template-runs/gha-90000000001-1.json" ]; then
  pass "template repo: collect-runs still writes a valid record"
else
  fail "template repo: collect-runs still writes a valid record"
fi

# ---- product tree with no .factory/ at all, schema only in factory-template ----
product="$tmp/product-no-factory"
install_product_scripts "$product"
mkdir -p "$product/factory-template/.factory/schemas"
cp -a "$ROOT/.factory/schemas/run-record.schema.json" \
  "$product/factory-template/.factory/schemas/run-record.schema.json"

if [ ! -e "$product/.factory" ] \
  && "$PYTHON" "$product/scripts/factory-collect-runs.py" \
    --from-json "$ROOT/tests/collect-runs/comments.json" \
    --out "$tmp/fallback-runs" >"$tmp/fallback-summary.txt" \
  && [ -f "$tmp/fallback-runs/gha-90000000001-1.json" ]; then
  pass "product repo with no .factory/: collect-runs uses factory-template schema"
else
  fail "product repo with no .factory/: collect-runs uses factory-template schema"
  cat "$tmp/fallback-summary.txt" 2>/dev/null || true
fi

# ---- FACTORY_TEMPLATE_DIR fallback when factory-template/ is absent ----
product_env="$tmp/product-env-template"
install_product_scripts "$product_env"
tpl_env="$tmp/pinned-template"
mkdir -p "$tpl_env/.factory/schemas"
cp -a "$ROOT/.factory/schemas/run-record.schema.json" \
  "$tpl_env/.factory/schemas/run-record.schema.json"

if FACTORY_TEMPLATE_DIR="$tpl_env" "$PYTHON" "$product_env/scripts/factory-collect-runs.py" \
  --from-json "$ROOT/tests/collect-runs/comments.json" \
  --out "$tmp/env-runs" >"$tmp/env-summary.txt" \
  && [ -f "$tmp/env-runs/gha-90000000001-1.json" ]; then
  pass "product repo: collect-runs uses FACTORY_TEMPLATE_DIR schema"
else
  fail "product repo: collect-runs uses FACTORY_TEMPLATE_DIR schema"
  cat "$tmp/env-summary.txt" 2>/dev/null || true
fi

# ---- reusable-factory-site install stages schemas into a product workspace ----
stage="$tmp/staged-product"
mkdir -p "$stage/.factory" "$stage/factory"
# Adopter shape: starter .factory/ without schemas, plus a product budget file.
cp "$ROOT/.factory/models.yaml" "$stage/.factory/models.yaml"
printf 'mode: product\n' >"$stage/.factory/mode.yml"
cp "$ROOT/factory/budget.yml" "$stage/factory/budget.yml"
tpl="$ROOT"
(
  cd "$stage"
  mkdir -p .factory
  if [ ! -f .factory/schemas/run-record.schema.json ]; then
    mkdir -p .factory
    rm -rf .factory/schemas
    cp -a "$tpl/.factory/schemas" .factory/schemas
  fi
  if [ ! -f factory/budget.yml ]; then
    mkdir -p factory
    cp "$tpl/factory/budget.yml" factory/budget.yml
  fi
)
install_product_scripts "$stage"

if [ -f "$stage/.factory/schemas/run-record.schema.json" ] \
  && "$PYTHON" "$stage/scripts/factory-collect-runs.py" \
    --from-json "$ROOT/tests/collect-runs/comments.json" \
    --out "$tmp/staged-runs" >"$tmp/staged-summary.txt" \
  && [ -f "$tmp/staged-runs/gha-90000000001-1.json" ]; then
  pass "reusable-factory-site staging copies schema into a product workspace"
else
  fail "reusable-factory-site staging copies schema into a product workspace"
  cat "$tmp/staged-summary.txt" 2>/dev/null || true
fi

# ---- workflow files actually contain the staging and template-dir wiring ----
for wf in \
  .github/workflows/reusable-factory-site.yml \
  docs/reusable-workflows/reusable-factory-site.yml
do
  if grep -Fq '.factory/schemas/run-record.schema.json' "$wf" \
    && grep -Fq 'cp -a "$tpl/.factory/schemas" .factory/schemas' "$wf" \
    && grep -Fq 'FACTORY_TEMPLATE_DIR:' "$wf" \
    && grep -Fq 'factory/budget.yml' "$wf"; then
    pass "workflow stages schemas and template dir: $wf"
  else
    fail "workflow stages schemas and template dir: $wf"
  fi
done

# ---- Architecture page can load the schema from the template checkout ----
arch_root="$tmp/arch-product"
mkdir -p "$arch_root/factory-template/.factory/schemas"
cp -a "$ROOT/.factory/schemas/run-record.schema.json" \
  "$arch_root/factory-template/.factory/schemas/run-record.schema.json"
if "$PYTHON" - "$arch_root" <<'PY'
import sys
from pathlib import Path

sys.path.insert(0, "scripts/factory-site-lib")
from factory_site.pages.architecture_data import load_schema

schema = load_schema(sys.argv[1])
if not isinstance(schema, dict) or "properties" not in schema:
    raise SystemExit("schema not loaded from factory-template")
if Path(sys.argv[1], ".factory/schemas/run-record.schema.json").exists():
    raise SystemExit("product root unexpectedly has a schema")
PY
then
  pass "architecture load_schema falls back to factory-template"
else
  fail "architecture load_schema falls back to factory-template"
fi

echo ""
echo "Results: $passed passed, $failed failed"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
