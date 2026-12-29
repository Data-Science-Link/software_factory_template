#!/usr/bin/env bash
# Adopter-repo overlay helper (#361, zero-touch tracked files).
#
# Reusable /oc workflows check out software_factory_template next to the product
# workspace, then relocate that checkout to $RUNNER_TEMP/factory-template.
# Factory scripts, opencode.json, models.yaml, schemas, and skills are read from
# FACTORY_TEMPLATE_DIR. This helper never copies, overwrites, or deletes any
# path in the adopter working tree.
#
#   relocate  — move $GITHUB_WORKSPACE/factory-template to $RUNNER_TEMP/factory-template
#   install   — record FACTORY_TEMPLATE_DIR / OPENCODE_CONFIG; do not touch the work tree
#   unstage   — drop a leftover factory-template checkout from the index; never restore
#               or rewrite tracked adopter files
#
# Manifest lives outside the git work tree (FACTORY_OVERLAY_MANIFEST, else RUNNER_TEMP/tmp).
set -euo pipefail

cmd="${1:-}"
usage() {
  echo "usage: $0 relocate | install | unstage" >&2
  exit 2
}

workspace_root() {
  if [ -n "${GITHUB_WORKSPACE:-}" ] && [ -d "${GITHUB_WORKSPACE}" ]; then
    printf '%s\n' "$GITHUB_WORKSPACE"
  else
    pwd
  fi
}

overlay_manifest_path() {
  if [ -n "${FACTORY_OVERLAY_MANIFEST:-}" ]; then
    printf '%s\n' "$FACTORY_OVERLAY_MANIFEST"
    return 0
  fi
  local base="${RUNNER_TEMP:-${TMPDIR:-/tmp}}"
  printf '%s\n' "$base/factory-overlay-manifest.txt"
}

template_dir() {
  local ws dest
  ws="$(workspace_root)"
  if [ -n "${FACTORY_TEMPLATE_DIR:-}" ] && [ -d "${FACTORY_TEMPLATE_DIR}/scripts" ]; then
    (cd "$FACTORY_TEMPLATE_DIR" && pwd)
    return 0
  fi
  if [ -n "${RUNNER_TEMP:-}" ] && [ -d "${RUNNER_TEMP}/factory-template/scripts" ]; then
    (cd "${RUNNER_TEMP}/factory-template" && pwd)
    return 0
  fi
  if [ -d "$ws/factory-template/scripts" ]; then
    (cd "$ws/factory-template" && pwd)
    return 0
  fi
  echo "factory-template-overlay: missing template scripts" >&2
  return 1
}

cmd_relocate() {
  local ws src dest
  ws="$(workspace_root)"
  src="$ws/factory-template"
  if [ ! -d "$src" ]; then
    dest="$(template_dir)"
    printf '%s\n' "$dest"
    if [ -n "${GITHUB_ENV:-}" ]; then
      printf 'FACTORY_TEMPLATE_DIR=%s\n' "$dest" >>"$GITHUB_ENV"
    fi
    return 0
  fi
  if [ -n "${RUNNER_TEMP:-}" ]; then
    mkdir -p "$RUNNER_TEMP"
    dest="$(cd "$RUNNER_TEMP" && pwd)/factory-template"
    src="$(cd "$src" && pwd)"
    if [ "$src" != "$dest" ]; then
      rm -rf "$dest"
      mv "$src" "$dest"
    fi
  else
    dest="$(cd "$src" && pwd)"
  fi
  printf '%s\n' "$dest"
  if [ -n "${GITHUB_ENV:-}" ]; then
    printf 'FACTORY_TEMPLATE_DIR=%s\n' "$dest" >>"$GITHUB_ENV"
  fi
}

cmd_install() {
  local tpl manifest top
  tpl="$(template_dir)"
  [ -d "$tpl/scripts" ] || { echo "factory install: missing template scripts" >&2; exit 1; }
  [ -f "$tpl/opencode.json" ] || { echo "factory install: missing template opencode.json" >&2; exit 1; }

  # Zero-touch: do not copy, overwrite, or delete any adopter path (tracked or not).
  # OPENCODE_CONFIG is the v1.19.5 env var that loads a custom config file.
  if [ -n "${GITHUB_ENV:-}" ]; then
    printf 'FACTORY_TEMPLATE_DIR=%s\n' "$tpl" >>"$GITHUB_ENV"
    printf 'OPENCODE_CONFIG=%s\n' "$tpl/opencode.json" >>"$GITHUB_ENV"
  fi
  export FACTORY_TEMPLATE_DIR="$tpl"
  export OPENCODE_CONFIG="$tpl/opencode.json"

  manifest="$(overlay_manifest_path)"
  mkdir -p "$(dirname "$manifest")"
  top="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  printf '# worktree %s\n' "$top" >"$manifest"
}

cmd_unstage() {
  git rev-parse --is-inside-work-tree >/dev/null

  # Only drop a nested factory-template checkout from the index. Never git-checkout
  # or rewrite tracked adopter files: install no longer mutates the work tree.
  if [ -e factory-template ] || git ls-files --error-unmatch -- factory-template >/dev/null 2>&1 \
    || [ -n "$(git ls-files -- factory-template 2>/dev/null || true)" ]; then
    git rm -r --cached --ignore-unmatch -- factory-template >/dev/null 2>&1 || true
    git reset -q -- factory-template >/dev/null 2>&1 || true
  fi
}

case "$cmd" in
  relocate) cmd_relocate ;;
  install) cmd_install ;;
  unstage) cmd_unstage ;;
  *) usage ;;
esac
