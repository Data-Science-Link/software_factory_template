#!/usr/bin/env bash
# Resolve which git checkout holds factory scripts at HEAD (template tag / default branch).
#
# In the template repo, that is the workspace root. In a product repo (#156), scripts are copied
# onto disk from factory-template but are not tracked in the product repo HEAD — trust lookups must
# use the pinned template checkout (FACTORY_TEMPLATE_DIR, RUNNER_TEMP/factory-template,
# or GITHUB_WORKSPACE/factory-template).
#
# Source this file, or run: factory-trusted-git.sh root | show <git-path> | ls-tree-scripts
set -euo pipefail

_factory_trusted_git_script_dir() {
  if [ -n "${BASH_SOURCE[0]:-}" ] && [ "${BASH_SOURCE[0]}" != "${0:-}" ]; then
    cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd
  else
    cd "$(dirname "$0")/.." && pwd
  fi
}

# Echo absolute path to a git dir whose HEAD contains scripts/opencode-artifact-scan.sh.
factory_trusted_git_root() {
  local workspace_root fallback dir
  fallback="$(_factory_trusted_git_script_dir)"
  workspace_root="${GITHUB_WORKSPACE:-$fallback}"

  if [ -n "${FACTORY_TEMPLATE_DIR:-}" ]; then
    dir="$(cd "$FACTORY_TEMPLATE_DIR" 2>/dev/null && pwd)" || true
    if [ -n "${dir:-}" ] && git -C "$dir" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
      && git -C "$dir" cat-file -e "HEAD:scripts/opencode-artifact-scan.sh" 2>/dev/null; then
      printf '%s\n' "$dir"
      return 0
    fi
  fi

  if [ -n "${RUNNER_TEMP:-}" ]; then
    dir="$RUNNER_TEMP/factory-template"
    if [ -d "$dir" ] && git -C "$dir" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
      && git -C "$dir" cat-file -e "HEAD:scripts/opencode-artifact-scan.sh" 2>/dev/null; then
      printf '%s\n' "$(cd "$dir" && pwd)"
      return 0
    fi
  fi

  dir="$workspace_root/factory-template"
  if [ -d "$dir" ] && git -C "$dir" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
    && git -C "$dir" cat-file -e "HEAD:scripts/opencode-artifact-scan.sh" 2>/dev/null; then
    printf '%s\n' "$(cd "$dir" && pwd)"
    return 0
  fi

  if git -C "$fallback" cat-file -e "HEAD:scripts/opencode-artifact-scan.sh" 2>/dev/null; then
    printf '%s\n' "$fallback"
    return 0
  fi

  echo "factory-trusted-git: no checkout with scripts/opencode-artifact-scan.sh at HEAD" >&2
  return 1
}

# git show HEAD:<path> from the trusted checkout into $2.
factory_trusted_show() {
  local git_path="$1" dest="$2" root
  root="$(factory_trusted_git_root)"
  git -C "$root" show "HEAD:$git_path" >"$dest"
}

# List scripts/ paths at HEAD in the trusted checkout.
factory_trusted_ls_tree_scripts() {
  local dest="$1" root
  root="$(factory_trusted_git_root)"
  git -C "$root" ls-tree -r --name-only HEAD -- scripts/ >"$dest"
}

if [ "${BASH_SOURCE[0]}" = "${0:-}" ]; then
  case "${1:-}" in
    root)
      factory_trusted_git_root
      ;;
    show)
      [ "${#}" -ge 3 ] || { echo "usage: $0 show <git-path> <dest-file>" >&2; exit 2; }
      factory_trusted_show "$2" "$3"
      ;;
    ls-tree-scripts)
      [ "${#}" -ge 2 ] || { echo "usage: $0 ls-tree-scripts <dest-file>" >&2; exit 2; }
      factory_trusted_ls_tree_scripts "$2"
      ;;
    *)
      echo "usage: $0 root | show <git-path> <dest> | ls-tree-scripts <dest>" >&2
      exit 2
      ;;
  esac
fi