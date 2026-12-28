#!/usr/bin/env bash
# Regression (#156 / perspectiverse #337): publish jobs read pristine factory scripts from the
# pinned template checkout HEAD, not the product repo HEAD (staged scripts are not in product git).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
fails=0
ok() { echo "OK    $1"; }
fail() { echo "FAIL  $1"; fails=$((fails + 1)); }

source="$root/scripts/factory-trusted-git.sh"

# --- Template self-run: workspace root has scripts at HEAD ---
if root_self="$(FACTORY_TEMPLATE_DIR= GITHUB_WORKSPACE="$root" bash "$root/scripts/factory-trusted-git.sh" root 2>/dev/null)" \
  && [ "$root_self" = "$root" ]; then
  ok "template mode: trusted root is the workspace"
else
  fail "template mode: expected trusted root $root, got ${root_self:-empty}"
fi

# --- Product mode: staged scripts on disk, template git holds HEAD ---
product="$work/product"
tpl="$work/factory-template"
mkdir -p "$product/scripts" "$tpl/scripts" "$tpl/.factory"
git init -q "$product"
git init -q "$tpl"
echo 'product only' >"$product/README.md"
cp "$root/scripts/opencode-artifact-scan.sh" "$product/scripts/opencode-artifact-scan.sh"
cp "$root/scripts/opencode-publish-spec.sh" "$product/scripts/opencode-publish-spec.sh"
cp "$root/scripts/factory-trusted-git.sh" "$product/scripts/factory-trusted-git.sh"
cp -a "$root/scripts/"*.sh "$tpl/scripts/"
cp -a "$root/scripts/"*.py "$tpl/scripts/" 2>/dev/null || true
cp "$root/.factory/models.yaml" "$tpl/.factory/models.yaml"
echo tpl >"$tpl/README.md"
git -C "$product" add README.md && git -C "$product" -c user.name=t -c user.email=t@t commit -q -m product
git -C "$tpl" add -A && git -C "$tpl" -c user.name=t -c user.email=t commit -q -m template

if ! git -C "$product" cat-file -e HEAD:scripts/opencode-artifact-scan.sh 2>/dev/null; then
  ok "product HEAD does not track opencode-artifact-scan.sh (simulates reusable workflow)"
else
  fail "fixture: product repo must not have scanner in HEAD"
fi

export GITHUB_WORKSPACE="$product"
export FACTORY_TEMPLATE_DIR="$tpl"
trusted_root="$(bash "$product/scripts/factory-trusted-git.sh" root)"
if [ "$trusted_root" = "$(cd "$tpl" && pwd)" ]; then
  ok "product mode: trusted root is factory-template"
else
  fail "product mode: expected template root, got $trusted_root"
fi

tmp="$(mktemp)"
if bash "$product/scripts/factory-trusted-git.sh" show scripts/opencode-artifact-scan.sh "$tmp"; then
  if cmp -s "$tmp" "$tpl/scripts/opencode-artifact-scan.sh"; then
    ok "product mode: show reads scanner from template HEAD"
  else
    fail "product mode: show output does not match template file"
  fi
else
  fail "product mode: show scripts/opencode-artifact-scan.sh"
fi

# Publish-spec pristine bootstrap (minimal happy path: agent failed → failure note, no scan of bad paths).
art="$work/artifacts"
mkdir -p "$art"
(
  cd "$product"
  export OC_ISSUE_NUMBER=337 OC_RUN_ID=52175665562 OC_ARTIFACT_DIR="$art"
  export OC_AGENT_RESULT=failure GITHUB_REPOSITORY=Data-Science-Link/perspectiverse
  export GH_TOKEN=unset_for_test
  PATH="$work/bin:$PATH"
  mkdir -p "$work/bin"
  printf '%s\n' '#!/usr/bin/env bash' 'echo "$@" >> '"$work/gh.log" >"$work/bin/gh"
  chmod +x "$work/bin/gh"
  bash scripts/opencode-publish-spec.sh
) >"$work/publish.log" 2>&1 && ok "publish-spec succeeds in product mode (failure note)" \
  || { fail "publish-spec in product mode"; cat "$work/publish.log"; }

# Missing template: must fail closed (not fall back to untrusted on-disk copy).
export FACTORY_TEMPLATE_DIR="$work/missing-template"
if bash "$product/scripts/factory-trusted-git.sh" root >/dev/null 2>"$work/err.txt"; then
  fail "missing template: should not resolve a trusted root"
else
  if grep -q 'opencode-artifact-scan.sh at HEAD' "$work/err.txt"; then
    ok "missing template: refuses when no trusted HEAD"
  else
    fail "missing template: unexpected error: $(cat "$work/err.txt")"
  fi
fi

if [ "$fails" -gt 0 ]; then
  echo "test-factory-trusted-git: $fails failure(s)"
  exit 1
fi
echo "test-factory-trusted-git: all passed"