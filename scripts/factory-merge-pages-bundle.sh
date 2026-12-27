#!/usr/bin/env bash
# Copy an extracted factory-site-bundle tree into a GitHub Pages site under factory/.
#
# Usage:
#   scripts/factory-merge-pages-bundle.sh <bundle-dir> <pages-site-root>
#
# Typically <bundle-dir> is the output of actions/download-artifact (factory-site-bundle).
set -euo pipefail

bundle="${1:?bundle directory}"
dest="${2:?pages site root}"

[ -d "$bundle" ] || { echo "factory-merge-pages-bundle: not a directory: $bundle" >&2; exit 1; }

mkdir -p "$dest/factory"
if command -v rsync >/dev/null 2>&1; then
  rsync -a --delete "${bundle}/" "${dest}/factory/"
else
  rm -rf "${dest}/factory"
  mkdir -p "$dest"
  cp -a "$bundle" "${dest}/factory"
fi
echo "Merged factory dashboard into ${dest}/factory/"