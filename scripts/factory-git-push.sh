#!/usr/bin/env bash
# Push to origin using GH_TOKEN via gh's credential helper (no persistent git config).
#   factory-git-push.sh scoped <branch>           — first push of a new branch
#   factory-git-push.sh lease <branch> <sha>     — one commit on top of <sha> (--force-with-lease)
set -euo pipefail

mode="${1:?usage: factory-git-push.sh scoped|lease ...}"
: "${GH_TOKEN:?GH_TOKEN is required for push}"
cred_helper="${OPENCODE_GIT_CREDENTIAL_HELPER:-!gh auth git-credential}"
push_git() {
  git -c credential.helper= -c "credential.helper=${cred_helper}" "$@"
}

case "$mode" in
  scoped)
    branch="${2:?branch name required}"
    push_git push -u origin "$branch"
    ;;
  lease)
    branch="${2:?branch name required}"
    expected="${3:?expected remote head SHA required}"
    [[ "$expected" =~ ^[0-9a-f]{40}$ ]] || { echo "push-lease: expected SHA is malformed" >&2; exit 1; }
    git check-ref-format --branch "$branch" >/dev/null 2>&1 || { echo "push-lease: bad branch name" >&2; exit 1; }
    parent="$(git rev-parse --verify --quiet HEAD^ || true)"
    if [ "$parent" != "$expected" ]; then
      echo "push-lease: HEAD is not a single commit on top of ${expected:0:12}; refusing" >&2
      exit 1
    fi
    push_git push --force-with-lease="refs/heads/${branch}:${expected}" origin "HEAD:refs/heads/${branch}"
    ;;
  *)
    echo "factory-git-push: unknown mode ${mode}" >&2
    exit 2
    ;;
esac