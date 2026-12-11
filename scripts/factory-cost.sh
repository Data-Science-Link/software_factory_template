#!/usr/bin/env bash
set -euo pipefail

# factory-cost.sh — DeepInfra cost for one issue, with the start value kept
# in an issue comment (no local state file).
#
# Usage:
#   scripts/factory-cost.sh start <issue> [key-name]
#       Read the key's current spend and post it on the issue as
#       "<!-- factory-cost-start: <spend> -->" plus a readable line.
#   scripts/factory-cost.sh end <issue> [key-name]
#       Find the latest start marker on the issue and print:
#         Cost: $X.XXXX on DeepInfra
#         Caching: ...
#       Refuses (exit 1) when the marker was posted after the first commit
#       on this branch that isn't on origin/main: the cost can't be measured.
#
# Key name: the optional third argument, else FACTORY_DEEPINFRA_KEY_NAME,
# else the only key on the account (scripts/deepinfra-cost.sh picks it, and
# stops with the list of names if there is more than one).
# A Cursor cloud agent, and any non-owner context with no DEEPINFRA_API_KEY,
# prints one Cost: line and exits 0. The key is never printed.
# Factory DeepInfra keys live only in the repo's GitHub Actions secrets
# (inference-only, per-key spend limit). Cloud agents run without secrets.
# When a measurement does run, gh must be able to reach its token: in desktop
# Cursor, run this script outside the agent sandbox (the sandbox can't read
# the macOS Keychain).
#
# scripts/test-factory-cost.sh sets FACTORY_COST_UNDER_TEST=1 so it can pick
# a context. Real runs leave that unset; a cloud agent cannot opt into
# measuring spend by setting FACTORY_COST_CONTEXT.

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
reader="$here/deepinfra-cost.sh"

usage() { echo "Usage: $0 <start|end> <issue-number> [key-name]" >&2; exit 1; }
die()   { echo "ERROR: $*" >&2; exit 1; }

# Sets COST_SKIP_LINE when this process must not call DeepInfra.
# Returns 0 to continue (skip line set, or measurement allowed).
# Returns 1 after an owner-facing error when the key is absent in an owner shell.
# Keep this function identical in scripts/deepinfra-cost.sh.
factory_cost_context() {
  local cloud=0 non_owner=0 key_set=0 mode=""
  COST_SKIP_LINE=""
  [ -n "${DEEPINFRA_API_KEY:-}" ] && key_set=1

  if [ "${FACTORY_COST_UNDER_TEST:-}" = "1" ]; then
    mode="${FACTORY_COST_CONTEXT:-}"
    case "$mode" in
      owner) ;;
      non-owner) non_owner=1 ;;
      cursor-cloud) cloud=1; non_owner=1 ;;
      "")
        echo "ERROR: FACTORY_COST_UNDER_TEST=1 requires FACTORY_COST_CONTEXT=owner, non-owner, or cursor-cloud." >&2
        return 1
        ;;
      *)
        echo "ERROR: FACTORY_COST_CONTEXT must be owner, non-owner, or cursor-cloud." >&2
        return 1
        ;;
    esac
  else
    # Cursor cloud VMs set CURSOR_AGENT and ship /opt/cursor/cloud-agent-tools.
    # CURSOR_CLOUD_AGENT covers a cloud agent that names itself directly.
    # A desktop agent may set CURSOR_AGENT without that directory.
    if [ -n "${CURSOR_CLOUD_AGENT:-}" ]; then
      cloud=1
    fi
    if [ -n "${CURSOR_AGENT:-}" ] && [ -d /opt/cursor/cloud-agent-tools ]; then
      cloud=1
    fi
    if [ "$cloud" -eq 1 ] || [ -n "${CURSOR_AGENT:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ] || [ "${CI:-}" = "true" ] || [ "${CI:-}" = "1" ]; then
      non_owner=1
    fi
  fi

  if [ "$cloud" -eq 1 ]; then
    COST_SKIP_LINE="Cost: not measured (Cursor cloud agent)"
    return 0
  fi
  if [ "$key_set" -eq 0 ] && [ "$non_owner" -eq 1 ]; then
    COST_SKIP_LINE="Cost: not measured (DEEPINFRA_API_KEY absent)"
    return 0
  fi
  if [ "$key_set" -eq 0 ]; then
    echo "ERROR: DEEPINFRA_API_KEY is not set. Factory DeepInfra keys live only in this repo's GitHub Actions secrets (inference-only, per-key spend limit). Cloud agents run without secrets and record: Cost: not measured (Cursor cloud agent)." >&2
    return 1
  fi
  return 0
}

command="${1:-}"
issue="${2:-}"
key_name="${3:-${FACTORY_DEEPINFRA_KEY_NAME:-}}"

if [ -z "$command" ] || [ -z "$issue" ]; then usage; fi
case "$command" in start|end) ;; *) usage ;; esac
[[ "$issue" =~ ^[0-9]+$ ]] || die "Issue must be a number, got \"$issue\"."
if ! factory_cost_context; then
  exit 1
fi
if [ -n "${COST_SKIP_LINE:-}" ]; then
  printf '%s\n' "$COST_SKIP_LINE"
  exit 0
fi
[ -n "${DEEPINFRA_API_KEY:-}" ] || die "DEEPINFRA_API_KEY is not set. Factory DeepInfra keys live only in this repo's GitHub Actions secrets (inference-only, per-key spend limit). Cloud agents run without secrets and record: Cost: not measured (Cursor cloud agent)."
for tool in gh git jq awk; do
  command -v "$tool" >/dev/null 2>&1 || die "$tool is required but not installed."
done
[ -f "$reader" ] || die "Missing $reader."

# Current spend, as a plain number (errors from the reader go to stderr).
read_spend() {
  bash "$reader" spend "$key_name" \
    || die "Could not read spend from DeepInfra (see the message above). Agent: stop here and tell the owner this message."
}

# First commit on this branch that isn't on origin/main, as a UTC ISO time
# (same form as GitHub's createdAt, so the two compare as plain strings).
# Uses the author time, which a rebase or amend doesn't move. Prints
# nothing when the branch has no commits of its own yet.
first_branch_commit_at() {
  local sha
  git rev-parse --verify -q origin/main >/dev/null \
    || die "origin/main not found. Run 'git fetch origin' and try again."
  sha="$(git log origin/main..HEAD --reverse --format=%H | awk 'NR == 1')"
  [ -n "$sha" ] || return 0
  TZ=UTC git log -1 --date=format-local:%Y-%m-%dT%H:%M:%SZ --format=%ad "$sha"
}

# Print the latest start marker on the issue as "<createdAt> <spend>".
# Reads `gh issue view --json comments` output on stdin. Only comments by
# the repo owner, members or collaborators count, so a stray comment can't
# fake the start value.
latest_marker() {
  jq -r '
    [ .comments[]
      | select((.authorAssociation // "") | test("^(OWNER|MEMBER|COLLABORATOR)$"))
      | select(.body | test("<!-- factory-cost-start: -?[0-9]+(\\.[0-9]+)? -->"))
      | { at: .createdAt,
          spend: ([.body | scan("<!-- factory-cost-start: (-?[0-9]+(?:\\.[0-9]+)?) -->")] | last | .[0]) } ]
    | sort_by(.at) | last // empty
    | "\(.at) \(.spend)"'
}

case "$command" in
  start)
    spend="$(read_spend)"
    now="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    body="<!-- factory-cost-start: $spend -->
Factory cost start: DeepInfra spend on the factory key was \$$(awk -v s="$spend" 'BEGIN { printf "%.4f", s }') at $now. \`scripts/factory-cost.sh end $issue\` reads this after the PR is open."
    gh issue comment "$issue" --body "$body" >/dev/null \
      || die "gh could not comment on issue #$issue. If gh says the token is invalid inside Cursor, run this command outside the sandbox (the sandbox can't read the macOS Keychain)."
    echo "Posted cost start on issue #$issue (spend \$$(awk -v s="$spend" 'BEGIN { printf "%.4f", s }'))."
    ;;

  end)
    comments="$(gh issue view "$issue" --json comments)" \
      || die "gh could not read issue #$issue. If gh says the token is invalid inside Cursor, run this command outside the sandbox."
    marker="$(printf '%s' "$comments" | latest_marker)" \
      || die "Could not parse the comments on issue #$issue."
    [ -n "$marker" ] || die "No factory-cost-start marker on issue #$issue. Run '$0 start $issue' before the work starts."
    start_at="${marker%% *}"
    start_spend="${marker#* }"

    # Late start: the marker must come before the branch's first commit.
    work_at="$(first_branch_commit_at)"
    if [ -n "$work_at" ] && [[ "$start_at" > "$work_at" ]]; then
      die "Cost start was posted after work began (start $start_at, first commit $work_at); cost can't be measured. Write 'Cost: not measured on DeepInfra (start was late on issue #$issue)' in the PR body and tell the owner."
    fi

    spend="$(read_spend)"

    # Month rollover: DeepInfra key spend resets each month, so the
    # difference is only exact when start and end fall in the same UTC month.
    if awk -v a="$spend" -v b="$start_spend" 'BEGIN { exit !(a < b) }'; then
      echo "NOTE: spend went down since the start marker ($start_at): the billing month rolled over. Only this month's part is known." >&2
      echo "Cost: at least \$$(awk -v s="$spend" 'BEGIN { printf "%.4f", s }') on DeepInfra (month rolled over; check the usage page for the full amount)"
    elif [ "${start_at:0:7}" != "$(date -u +%Y-%m)" ]; then
      echo "NOTE: the start marker ($start_at) is from an earlier month. If spend reset, this number is wrong." >&2
      echo "Cost: \$$(awk -v a="$spend" -v b="$start_spend" 'BEGIN { printf "%.4f", a - b }') on DeepInfra (month changed during the run; check the usage page)"
    else
      echo "Cost: \$$(awk -v a="$spend" -v b="$start_spend" 'BEGIN { printf "%.4f", a - b }') on DeepInfra"
    fi
    echo "Caching: check the DeepInfra usage page (cached input tokens per model); the key-limits API gives spend only"
    ;;
esac
