#!/usr/bin/env bash
set -euo pipefail

# deepinfra-cost.sh — read DeepInfra spend from the payment/key-limits API.
#
# Usage:
#   deepinfra-cost.sh spend [key-name]
#       Print the current spend for KEY-NAME as a plain number. This is the
#       API reader that scripts/factory-cost.sh uses.
#
#   deepinfra-cost.sh start [key-name]
#       Save the current-month spend for KEY-NAME to .factory-cost-start.
#       .factory-cost-start is gitignored (never committed).
#
#   deepinfra-cost.sh end [key-name]
#       Print the difference between the current spend and the saved start
#       value: "Cost: $X.XXXX on DeepInfra". Also prints caching info if
#       the response includes cached_input tokens.
#
# For factory runs, prefer scripts/factory-cost.sh (keeps the start value
# in an issue comment, so there's no local state file).
#
# Key name: the argument, else FACTORY_DEEPINFRA_KEY_NAME. If neither is set
# and the account has exactly one key, that key is used; with more than one,
# the script stops and lists the names.
#
# Requires DEEPINFRA_API_KEY only when an owner shell or a non-owner run that
# already has the key (GitHub Actions) is measuring spend. A Cursor cloud
# agent, and any non-owner context with no key, prints one Cost: line and
# exits 0. The key is sent to curl on stdin when a measurement runs, so it
# never shows in the process list, and it is never printed.
# Factory DeepInfra keys live only in the repo's GitHub Actions secrets
# (inference-only, per-key spend limit). Cloud agents run without secrets.
#
# scripts/test-factory-cost.sh sets FACTORY_COST_UNDER_TEST=1 so it can pick
# a context. Real runs leave that unset.

GITIGNORE_DIR="$(git rev-parse --show-toplevel 2>/dev/null || echo '.' )"
STATE_FILE="${GITIGNORE_DIR}/.factory-cost-start"

command="${1:-}"
key_name="${2:-${FACTORY_DEEPINFRA_KEY_NAME:-}}"

if [ -z "$command" ]; then
  echo "Usage: $0 <spend|start|end> [key-name]" >&2
  exit 1
fi

# Sets COST_SKIP_LINE when this process must not call DeepInfra.
# Returns 0 to continue (skip line set, or measurement allowed).
# Returns 1 after an owner-facing error when the key is absent in an owner shell.
# Keep this function identical in scripts/factory-cost.sh.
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

if ! factory_cost_context; then
  exit 1
fi
if [ -n "${COST_SKIP_LINE:-}" ]; then
  printf '%s\n' "$COST_SKIP_LINE"
  exit 0
fi

if [ -z "${DEEPINFRA_API_KEY:-}" ]; then
  echo "ERROR: DEEPINFRA_API_KEY is not set. Factory DeepInfra keys live only in this repo's GitHub Actions secrets (inference-only, per-key spend limit). Cloud agents run without secrets and record: Cost: not measured (Cursor cloud agent)." >&2
  exit 1
fi

for tool in curl jq awk; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "ERROR: $tool is required but not installed." >&2
    exit 1
  fi
done

# Fetch spend from DeepInfra payment/key-limits. The auth header is read
# from stdin (-H @-) so the key is not in curl's arguments.
response="$(printf 'Authorization: Bearer %s\n' "$DEEPINFRA_API_KEY" \
  | curl -s -f -H @- "https://api.deepinfra.com/payment/key-limits" 2>/dev/null || true)"

if [ -z "$response" ]; then
  echo "ERROR: No response from DeepInfra API. Check your network and key." >&2
  exit 1
fi

# The response is a flat array of key objects: [ { "name": "...", "spend": ..., ... }, ... ]

# No key name given: use the only key, or stop and list the names.
if [ -z "$key_name" ]; then
  count="$(printf '%s' "$response" | jq -r 'length' 2>/dev/null || echo "")"
  if [ "$count" = "1" ]; then
    key_name="$(printf '%s' "$response" | jq -r '.[0].name // empty' 2>/dev/null || echo "")"
  elif [ -n "$count" ] && [ "$count" -gt 1 ] 2>/dev/null; then
    echo "ERROR: $count DeepInfra keys found, so the script can't pick one. Owner: set FACTORY_DEEPINFRA_KEY_NAME to one of these names:" >&2
    printf '%s' "$response" | jq -r '.[].name | "  " + .' >&2 2>/dev/null || echo "  could not list keys" >&2
    exit 1
  fi
  if [ -z "$key_name" ]; then
    echo "ERROR: No DeepInfra key found in the key-limits response. Owner: check the key on DeepInfra's API keys page." >&2
    exit 1
  fi
fi

# Parse the spend for the key name
spend="$(printf '%s' "$response" | jq -r --arg name "$key_name" \
  'first(.[] | select(.name == $name) | .spend) // empty' 2>/dev/null || echo "")"

if [ -z "$spend" ] || [ "$spend" = "null" ]; then
  echo "ERROR: Key name \"$key_name\" not found in DeepInfra response." >&2
  echo "" >&2
  echo "Available key names:" >&2
  printf '%s' "$response" | jq -r '.[].name' >&2 2>/dev/null || echo "could not list keys" >&2
  exit 1
fi

if ! awk -v s="$spend" 'BEGIN { exit !(s ~ /^-?[0-9]+(\.[0-9]+)?([eE][-+]?[0-9]+)?$/) }'; then
  echo "ERROR: Spend for \"$key_name\" is not a number." >&2
  exit 1
fi

# Caching info: check the response for cached_input fields
cached_input="$(printf '%s' "$response" | jq -r '[.[] | .cached_input // empty] | first // empty' 2>/dev/null || echo "")"

case "$command" in
  spend)
    awk -v s="$spend" 'BEGIN { printf "%.6f\n", s }'
    ;;

  start)
    echo "$spend" > "$STATE_FILE"
    echo "Saved start spend $spend for key \"$key_name\" to $STATE_FILE"
    ;;

  end)
    if [ ! -f "$STATE_FILE" ]; then
      echo "ERROR: No start state found. Run '$0 start' first." >&2
      exit 1
    fi
    start_spend="$(cat "$STATE_FILE")"
    diff="$(awk -v a="$spend" -v b="$start_spend" 'BEGIN { printf "%.6f", a - b }')"

    # Check for month rollover — if end is lower than start the billing
    # period reset and key-limits spend is for the new month only.
    if awk -v d="$diff" 'BEGIN { exit !(d < 0) }'; then
      echo "NOTE: spend went down (month may have rolled over)." >&2
      echo "Cost: see usage page — month rolled over during the run" >&2
      echo "Caching: see usage page" >&2
      exit 0
    fi

    formatted="$(awk -v d="$diff" 'BEGIN { printf "%.4f", d }')"
    echo "Cost: \$$formatted on DeepInfra"

    # /payment/key-limits does not reliably return cached_input across all
    # key types; check the field and fall back to telling the human.
    if [ -n "$cached_input" ] && [ "$cached_input" != "null" ] && [ "$cached_input" != "0" ]; then
      echo "Caching: yes - cached_input tokens: $cached_input"
    else
      echo "Caching: check usage page (cached tokens per model; the API may not expose this field)"
    fi
    ;;

  *)
    echo "Usage: $0 <spend|start|end> [key-name]" >&2
    exit 1
    ;;
esac
