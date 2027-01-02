#!/usr/bin/env bash
# Shared helpers for opencode-agent-*.sh and opencode-spec-run.sh (sourced).
set -euo pipefail

agent_refuse_github_token() {
  local label="${1:-agent}"
  unset GITHUB_TOKEN GH_TOKEN ACTIONS_ID_TOKEN_REQUEST_TOKEN ACTIONS_ID_TOKEN_REQUEST_URL || true
  if [ -n "${GH_TOKEN:-}${GITHUB_TOKEN:-}" ]; then
    echo "${label}: a GitHub token is still set; refusing to run the agent" >&2
    exit 1
  fi
}

agent_export_opencode_runtime() {
  export CI=true
  export OPENCODE_CLIENT=cli
  if [ -f "${OPENCODE_CONFIG:-}" ]; then
    OPENCODE_CONFIG_CONTENT="$(
      python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1], encoding="utf-8"))))' "$OPENCODE_CONFIG"
    )"
    export OPENCODE_CONFIG_CONTENT
  fi
}

agent_validate_oc_model() {
  local label="$1" models_yaml="$2" check_py="$3"
  : "${OC_MODEL:?OC_MODEL is required (model_id output of the run-start step)}"
  python3 "$check_py" ${models_yaml:+--models "$models_yaml"} "$OC_MODEL" \
    || { echo "${label}: OC_MODEL is not a deepinfra model listed in .factory/models.yaml; refusing" >&2; exit 1; }
  printf '%s\n' "$OC_MODEL"
}