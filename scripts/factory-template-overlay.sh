#!/usr/bin/env bash
# Adopter-repo overlay helper (#361).
#
# Reusable /oc workflows check out software_factory_template and copy tooling into the
# product workspace. Those copies (and a factory-template/ checkout inside the work tree)
# must not land in changes.patch or the publish commit.
#
#   relocate  — move $GITHUB_WORKSPACE/factory-template to $RUNNER_TEMP/factory-template
#   install   — copy template tooling into the workspace and record untracked overlay paths
#   unstage   — drop overlay paths that were not in HEAD, plus any leftover factory-template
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

record_untracked() {
  local manifest="$1"
  shift
  local root item
  : >"$manifest"
  for root in "$@"; do
    [ -e "$root" ] || [ -L "$root" ] || continue
    if [ -d "$root" ] && [ ! -L "$root" ]; then
      while IFS= read -r -d '' item; do
        if ! git ls-files --error-unmatch -- "$item" >/dev/null 2>&1; then
          printf '%s\n' "$item" >>"$manifest"
        fi
      done < <(find "$root" \( -type f -o -type l \) -print0)
    else
      if ! git ls-files --error-unmatch -- "$root" >/dev/null 2>&1; then
        printf '%s\n' "$root" >>"$manifest"
      fi
    fi
  done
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
  local tpl manifest
  tpl="$(template_dir)"
  [ -d "$tpl/scripts" ] || { echo "factory install: missing template scripts" >&2; exit 1; }

  rm -rf scripts
  cp -a "$tpl/scripts" scripts
  cp "$tpl/requirements-factory.txt" requirements-factory.txt
  cp "$tpl/opencode.json" opencode.json
  mkdir -p .factory
  local f
  for f in FACTORY.md DOCS.md actions-security.md; do
    [ -f "$tpl/.factory/$f" ] && cp "$tpl/.factory/$f" ".factory/$f"
  done
  rm -rf .factory/skills
  cp -a "$tpl/.factory/skills" .factory/skills
  # Canonical routing lives in the pinned template tag (#156). A product
  # repo's starter .factory/models.yaml has no routing_rules/token_priors,
  # so use the template copy unless the repo committed a full override (v0.1.3).
  if [ ! -f .factory/models.yaml ] || ! grep -q '^routing_rules:' .factory/models.yaml; then
    cp "$tpl/.factory/models.yaml" .factory/models.yaml
  fi
  # Run records are validated against this schema in the record job.
  if [ ! -d .factory/schemas ]; then
    cp -a "$tpl/.factory/schemas" .factory/schemas
  fi

  manifest="$(overlay_manifest_path)"
  mkdir -p "$(dirname "$manifest")"
  record_untracked "$manifest" \
    scripts \
    .factory/skills \
    .factory/schemas \
    .factory/FACTORY.md \
    .factory/DOCS.md \
    .factory/actions-security.md \
    .factory/models.yaml \
    requirements-factory.txt \
    opencode.json
  # Bind the manifest to this work tree so a nested PR checkout (/oc fix) does not
  # unstage a worker file that happens to share a template path.
  local top tmp
  top="$(git rev-parse --show-toplevel)"
  tmp="$(mktemp)"
  {
    printf '# worktree %s\n' "$top"
    cat "$manifest"
  } >"$tmp"
  mv "$tmp" "$manifest"
}

cmd_unstage() {
  git rev-parse --is-inside-work-tree >/dev/null

  if [ -e factory-template ] || git ls-files --error-unmatch -- factory-template >/dev/null 2>&1 \
    || [ -n "$(git ls-files -- factory-template 2>/dev/null || true)" ]; then
    git rm -r --cached --ignore-unmatch -- factory-template >/dev/null 2>&1 || true
    git reset -q -- factory-template >/dev/null 2>&1 || true
  fi

  local manifest path top recorded
  manifest="$(overlay_manifest_path)"
  [ -f "$manifest" ] || return 0
  top="$(git rev-parse --show-toplevel)"
  recorded="$(sed -n 's/^# worktree //p' "$manifest" | head -n 1)"
  if [ -n "$recorded" ] && [ "$recorded" != "$top" ]; then
    return 0
  fi
  while IFS= read -r path || [ -n "$path" ]; do
    [ -n "$path" ] || continue
    case "$path" in
      \#* | '') continue ;;
      /* | *..*) continue ;;
    esac
    if git cat-file -e "HEAD:$path" 2>/dev/null; then
      continue
    fi
    git rm --cached --ignore-unmatch -- "$path" >/dev/null 2>&1 || true
    git reset -q -- "$path" >/dev/null 2>&1 || true
  done <"$manifest"
}

case "$cmd" in
  relocate) cmd_relocate ;;
  install) cmd_install ;;
  unstage) cmd_unstage ;;
  *) usage ;;
esac
