#!/usr/bin/env bash
# Test runner for scripts/factory-route-model.py
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if ! python3 -c "import yaml" 2>/dev/null; then
  echo "FAIL  PyYAML not installed; run: pip install -r requirements-factory.txt"
  exit 1
fi

PY=(python3 scripts/factory-route-model.py)
MODELS=".factory/models.yaml"
tmpdir="$(mktemp -d)"
trap 'rm -rf "$tmpdir"' EXIT

passed=0
failed=0

note() { printf 'PASS  %s\n' "$1"; passed=$((passed + 1)); }
fail() { printf 'FAIL  %s\n' "$1"; failed=$((failed + 1)); }

FLASH="deepseek-ai/DeepSeek-V4-Flash-0731"
QWEN="Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo"

# Default: simple approved spec fixture
if out="$("${PY[@]}" tests/run-start/spec-approved-simple-normal.md --models "$MODELS" 2>&1)" \
  && echo "$out" | grep -q "model: $FLASH" \
  && echo "$out" | grep -q "routed_rule: default"; then
  note "default route -> Flash"
else
  fail "default route"; echo "$out" | head -5
fi

# model:strong label -> fallback
printf 'model:strong\n' >"$tmpdir/labels.txt"
if out="$("${PY[@]}" tests/run-start/spec-approved-simple-normal.md --models "$MODELS" \
  --labels "$tmpdir/labels.txt" 2>&1)" \
  && echo "$out" | grep -q "model: $QWEN" \
  && echo "$out" | grep -q "routed_rule: strong"; then
  note "model:strong label -> Qwen fallback"
else
  fail "model:strong label"; echo "$out" | head -5
fi

# Adopter complexity:* label does not change routing
printf 'complexity:complex\nwork_type:code\n' >"$tmpdir/adopter.txt"
if out="$("${PY[@]}" tests/run-start/spec-approved-high-risk.md --models "$MODELS" \
  --labels "$tmpdir/adopter.txt" 2>&1)" \
  && echo "$out" | grep -q "model: $FLASH"; then
  note "complexity/work_type labels ignored -> still default"
else
  fail "adopter labels ignored"; echo "$out" | head -5
fi

# Legacy adopter models.yaml (routing_rules only)
if out="$("${PY[@]}" tests/run-start/spec-approved-simple-normal.md \
  --models tests/run-start/models-legacy-adopter.yaml 2>&1)" \
  && echo "$out" | grep -q "model: example/Product-Default"; then
  note "legacy routing_rules starter still routes"
else
  fail "legacy adopter models"; echo "$out" | head -5
fi

echo "route-model tests: $passed passed, $failed failed"
[ "$failed" -eq 0 ]