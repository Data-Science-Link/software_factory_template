#!/usr/bin/env bash
# Resolve GitHub Pages deploy mode for reusable-factory-site (offline-testable).
#
# Usage:
#   scripts/factory-site-deploy-mode.sh [--workflows-dir DIR] [--deploy-mode MODE] [--deploy-pages BOOL]
#   scripts/factory-site-deploy-mode.sh ... --github-output "$GITHUB_OUTPUT"
#
# Modes: auto | standalone | artifact-only
# Emits to stdout (or GITHUB_OUTPUT): resolved, pages_deploy, base_path (always empty; use FACTORY_SITE_BASE_PATH to opt in)
set -euo pipefail

WORKFLOWS_DIR=".github/workflows"
DEPLOY_MODE="auto"
DEPLOY_PAGES="true"
GITHUB_OUTPUT_FILE=""

while [ $# -gt 0 ]; do
  case "$1" in
    --workflows-dir)
      WORKFLOWS_DIR="$2"
      shift 2
      ;;
    --deploy-mode)
      DEPLOY_MODE="$2"
      shift 2
      ;;
    --deploy-pages)
      DEPLOY_PAGES="$2"
      shift 2
      ;;
    --github-output)
      GITHUB_OUTPUT_FILE="$2"
      shift 2
      ;;
    -h | --help)
      sed -n '2,8p' "$0"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

emit() {
  local key="$1"
  local val="$2"
  if [ -n "$GITHUB_OUTPUT_FILE" ]; then
    printf '%s=%s\n' "$key" "$val" >>"$GITHUB_OUTPUT_FILE"
  fi
  printf '%s=%s\n' "$key" "$val"
}

case "$DEPLOY_MODE" in
  auto | standalone | artifact-only) ;;
  *)
    echo "Invalid deploy_mode: $DEPLOY_MODE" >&2
    exit 1
    ;;
esac

resolved="$DEPLOY_MODE"
if [ "$resolved" = "auto" ]; then
  if [ "$DEPLOY_PAGES" = "false" ]; then
    resolved="artifact-only"
  else
    resolved="standalone"
    if [ -d "$WORKFLOWS_DIR" ]; then
      for f in "$WORKFLOWS_DIR"/*; do
        [ -f "$f" ] || continue
        base="$(basename "$f")"
        case "$base" in
          factory-site.yml | factory-site.yaml) continue ;;
        esac
        case "$base" in
          *.yml | *.yaml) ;;
          *) continue ;;
        esac
        if grep -q 'actions/deploy-pages' "$f" 2>/dev/null; then
          resolved="artifact-only"
          echo "Another GitHub Pages deploy workflow detected: $base" >&2
          break
        fi
      done
    fi
  fi
fi

if [ "$resolved" = "standalone" ]; then
  pages_deploy="true"
else
  pages_deploy="false"
fi
# Relative links/assets need no <base> tag (works at site root and under /<repo>/factory/).
# Opt in via FACTORY_SITE_BASE_PATH or --base-path when a host truly needs it.
base_path=""

emit "resolved" "$resolved"
emit "pages_deploy" "$pages_deploy"
emit "base_path" "$base_path"