#!/usr/bin/env bash
# Shared helpers for opencode-publish-*.sh (sourced, not executed).
set -euo pipefail

factory_publish_block() {
  bash "${PRISTINE_DIR:?}/opencode-text-block.sh" fence "$@"
}

# Canonical approved spec into $1 (#75). Uses PRISTINE_DIR/opencode-build-context.py.
canonical_spec_into() {
  local dest="$1" meta_path="$2" issue_num="$3" rc=0 want
  spec_id="$(sed -n 's/^spec_comment_id=//p' "$meta_path" 2>/dev/null | head -n 1)"
  python3 "$PRISTINE_DIR/opencode-build-context.py" --print-spec "$spec_id" \
    --repo "${GITHUB_REPOSITORY:-}" --issue "$issue_num" ${OC_SPEC_FIXTURE:+--from-json "$OC_SPEC_FIXTURE"} >"$dest" || rc=$?
  if [ "$rc" -eq 0 ]; then
    spec_source="checked by publish against the comment"
    return 0
  fi
  [ "$rc" -eq 3 ] || return 1
  want="$(sed -n 's/^spec_sha256=//p' "$meta_path" 2>/dev/null | head -n 1)"
  python3 "$PRISTINE_DIR/opencode-build-context.py" --check-spec-file "$OC_ARTIFACT_DIR/spec.md" >"$dest" || return 1
  if [ -z "$want" ] || [ "$(sha256sum <"$dest" | cut -d' ' -f1)" != "$want" ]; then
    echo "publish: job A's spec.md does not match its spec_sha256; refusing" >&2
    return 1
  fi
  spec_source="checked by publish against job A's copy only (this job's token can't read issue comments; give the publish job issues: read)"
  echo "publish: cannot re-fetch spec comment ${spec_id} (HTTP 403); using job A's validated copy" >&2
}

mark_new_scripts_executable() { # $1 = base commit
  local p
  git diff --cached --name-only --diff-filter=A -z "$1" -- 'scripts/' | while IFS= read -r -d '' p; do
    case "$p" in scripts/*/*) continue ;; scripts/*.sh | scripts/*.py) ;; *) continue ;; esac
    [ "$(git ls-files -s -- "$p" | cut -d' ' -f1)" = 100644 ] || continue
    [ "$(git cat-file blob ":$p" 2>/dev/null | head -c 2)" = '#!' ] || continue
    git update-index --chmod=+x -- "$p"
    echo "harness: staged new script $p as executable (#101)"
  done
}

publish_unstage_factory_template() {
  local here overlay
  here="$(dirname "${BASH_SOURCE[0]}")"
  overlay="$PRISTINE_DIR/factory-template-overlay.sh"
  if [ -s "$overlay" ]; then
    bash "$overlay" unstage
  elif [ -f "$here/factory-template-overlay.sh" ]; then
    bash "$here/factory-template-overlay.sh" unstage
  fi
}

publish_cost_line() { # reads OC_ARTIFACT_DIR/usage-metrics.md; prints one Cost: line
  local metrics reported
  metrics="${OC_ARTIFACT_DIR:-.}/usage-metrics.md"
  cost_line="Cost: not measured on DeepInfra (opencode session export unavailable)"
  if [ -f "$metrics" ]; then
    reported="$(grep -F 'OpenCode-reported cost:' "$metrics" | sed 's/^- OpenCode-reported cost: //' || true)"
    if [ -z "$reported" ]; then
      reported="$(sed -n 's/^- OpenCode-reported cost: //p' "$metrics" | head -n 1 || true)"
    fi
    if [ -n "$reported" ] && [ "$reported" != "not available" ] && [ "$reported" != "not measured" ] \
      && [[ "$reported" =~ ^\$[0-9] ]]; then
      cost_line="Cost: ${reported} on DeepInfra (OpenCode export; factory metering is issue #30)"
    fi
  fi
  printf '%s\n' "$cost_line"
}