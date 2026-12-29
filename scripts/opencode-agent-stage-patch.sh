#!/usr/bin/env bash
# Stage the worker's tree into $OC_ARTIFACT_DIR/changes.patch (harness-owned; #75, #101, #197, #361).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
: "${OC_ARTIFACT_DIR:?OC_ARTIFACT_DIR is required}"

spec_copy="${1:-}"
spec_path="${2:-}"
base_ref="${3:-HEAD}"

rm -f gitleaks_*.tar.gz opencode-linux-*.tar.gz 2>/dev/null || true
g() { git -c core.hooksPath=/dev/null --no-pager "$@"; }
g add -A -- . \
  ":(exclude)*.tar.gz" \
  ":(exclude)*.tgz" \
  ":(exclude)*.zip" \
  ":(exclude)gitleaks_*" \
  ":(exclude)factory-template" \
  ":(exclude)factory-template/**"
if [ -n "$spec_copy" ] && [ -f "$spec_copy" ]; then
  bash "$here/opencode-stage-spec-files.sh" --spec "$spec_copy"
fi
mark_new_scripts_executable() {
  local p
  g diff --cached --name-only --diff-filter=A -z "$1" -- 'scripts/' | while IFS= read -r -d '' p; do
    case "$p" in scripts/*/*) continue ;; scripts/*.sh | scripts/*.py) ;; *) continue ;; esac
    [ "$(g ls-files -s -- "$p" | cut -d' ' -f1)" = 100644 ] || continue
    [ "$(g cat-file blob ":$p" 2>/dev/null | head -c 2)" = '#!' ] || continue
    g update-index --chmod=+x -- "$p"
    echo "harness: staged new script $p as executable (#101)"
  done
}
mark_new_scripts_executable "$base_ref"
if [ -f "$here/factory-template-overlay.sh" ]; then
  bash "$here/factory-template-overlay.sh" unstage
fi
g diff --cached --binary >"$OC_ARTIFACT_DIR/changes.patch" || true