#!/usr/bin/env bash
# Job A helper: run OpenCode headless, emit patch + summary artifacts. No GitHub token at all.
# --print-prompt: build and print the prompt, then exit (tests; no key, no opencode).
set -euo pipefail

print_only=no
if [ "${1:-}" = "--print-prompt" ]; then print_only=yes; fi

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
factory_root="$(cd "$here/.." && pwd)"
export FACTORY_TEMPLATE_DIR="${FACTORY_TEMPLATE_DIR:-$factory_root}"
export OPENCODE_CONFIG="${OPENCODE_CONFIG:-$factory_root/opencode.json}"

: "${OC_INSTRUCTION:?OC_INSTRUCTION is required}"
: "${OC_ISSUE_NUMBER:?OC_ISSUE_NUMBER is required}"
: "${OC_ARTIFACT_DIR:?OC_ARTIFACT_DIR is required}"
if [ "$print_only" = no ]; then : "${DEEPINFRA_API_KEY:?DEEPINFRA_API_KEY is required}"; fi
# #92: the model is exactly what run start routed (scripts/factory-run-start.py), passed by the
# workflow as OC_MODEL from the run-start step. Checked against .factory/models.yaml on this
# trusted checkout before the worker starts; nothing in the prompt, the spec or the worker's
# files can change it (it is a fixed --model argument).
oc_model=''
if [ "$print_only" = no ]; then
  : "${OC_MODEL:?OC_MODEL is required (model_id output of the run-start step)}"
  python3 "$here/factory-check-model.py" "$OC_MODEL" \
    || { echo "agent-run: OC_MODEL is not a deepinfra model listed in .factory/models.yaml; refusing" >&2; exit 1; }
  oc_model="$OC_MODEL"
fi

mkdir -p "$OC_ARTIFACT_DIR"

# Strip leading /oc (issue comments only; body passed via env, never shell-interpolated event JSON).
instruction="${OC_INSTRUCTION#"${OC_INSTRUCTION%%[![:space:]]*}"}"
instruction="${instruction#\/oc}"
instruction="${instruction#"${instruction%%[![:space:]]*}"}"

if [ -z "$instruction" ]; then
  printf '%s\n' empty_instruction >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
  echo "agent-run: empty instruction after /oc prefix" >&2
  exit 1
fi
# "/oc spec" belongs to opencode-spec.yml (#78): never start a build worker for it.
if [[ "$instruction" =~ ^spec([[:space:]]|$) ]]; then
  echo "agent-run: '/oc spec' is handled by the opencode-spec workflow; no build run" >&2
  exit 1
fi

unset GITHUB_TOKEN GH_TOKEN ACTIONS_ID_TOKEN_REQUEST_TOKEN ACTIONS_ID_TOKEN_REQUEST_URL || true
if [ -n "${GH_TOKEN:-}${GITHUB_TOKEN:-}" ]; then
  echo "agent-run: a GitHub token is still set; refusing to run the agent" >&2
  exit 1
fi

# Issue context from scripts/opencode-build-context.py (earlier step). Read the spec id now,
# before the model runs, so a model edit to the artifact dir can't change it.
context_file="$OC_ARTIFACT_DIR/issue-context.md"
meta_file="$OC_ARTIFACT_DIR/context-meta.txt"
spec_id="$(sed -n 's/^spec_comment_id=//p' "$meta_file" 2>/dev/null | head -n 1 || true)"
spec_sha="$(sed -n 's/^spec_sha256=//p' "$meta_file" 2>/dev/null | head -n 1 || true)"
case "$spec_id" in '' | *[!0-9]*) spec_id=none ;; esac
# The approved spec, copied exactly by script (#75): read it now, before the model runs, into a
# file outside the artifact dir and the worktree, and check it against the context step's hash.
spec_path="factory/specs/issue-${OC_ISSUE_NUMBER}.md"
spec_copy=''
if [ "$spec_id" != none ]; then
  spec_copy="$(mktemp)"
  cp "$OC_ARTIFACT_DIR/spec.md" "$spec_copy" 2>/dev/null || { echo "agent-run: spec.md missing for spec comment $spec_id" >&2; exit 1; }
  if [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" != "$spec_sha" ]; then
    echo "agent-run: spec.md does not match spec_sha256 from the context step; refusing" >&2
    exit 1
  fi
fi
spec_changed=no
write_spec() { # (re)write the exact spec into the worktree; sets spec_changed=yes if it differed
  [ -n "$spec_copy" ] || return 0
  if [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" != "$spec_sha" ]; then
    echo "agent-run: the saved spec copy changed during the run; refusing" >&2
    exit 1
  fi
  mkdir -p "$(dirname "$spec_path")"
  if [ -f "$spec_path" ] && [ ! -L "$spec_path" ] && cmp -s "$spec_copy" "$spec_path"; then return 0; fi
  rm -f "$spec_path"
  cp "$spec_copy" "$spec_path"
  spec_changed=yes
}
if [ -f "$context_file" ]; then
  context="$(cat "$context_file")"
  if [ "$spec_id" = none ]; then spec_note_ctx="none found (issue body + /oc instruction only)"; else spec_note_ctx="owner comment $spec_id"; fi
else
  context="(issue context step did not run; only the /oc instruction is available)"
  spec_note_ctx="not fetched (context step missing)"
fi
if [ -n "$spec_copy" ]; then
  spec_rule="The approved spec is already saved at ${spec_path} by the harness (an exact copy of the
owner's approved spec comment). Do not create, edit, copy or delete that file: the harness
overwrites it after you finish, so any change you make to it is discarded."
else
  spec_rule="No approved spec was found, so the harness writes no ${spec_path}. Do not write one."
fi

export CI=true
export OPENCODE_CLIENT=cli
# OPENCODE_CONFIG_CONTENT loads after project opencode.json (v1.19.5), so the pinned
# template config wins even if the adopter tree already has its own opencode.json.
if [ -f "$OPENCODE_CONFIG" ]; then
  OPENCODE_CONFIG_CONTENT="$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1], encoding="utf-8"))))' "$OPENCODE_CONFIG")"
  export OPENCODE_CONFIG_CONTENT
fi

static_prefix="$(bash "$here/opencode-prompt.sh" build)"
prompt="${static_prefix}
Issue number: #${OC_ISSUE_NUMBER}

${spec_rule}

<issue-context>
${context}
=== END ISSUE CONTEXT ===
</issue-context>

Owner instruction (from /oc comment):
${instruction}
"

if [ "$print_only" = yes ]; then
  printf '%s\n' "$prompt"
  exit 0
fi

export OC_AGENT_JOB_START_SECONDS="${SECONDS}"
git_state() { { cat .git/config; cat .git/info/attributes 2>/dev/null || true; } | sha256sum; }
git_before="$(git_state)"
# shellcheck source=opencode-verify-repair.sh
source "$here/opencode-verify-repair.sh"

write_spec
log="$OC_ARTIFACT_DIR/opencode.log"
jsonl="$OC_ARTIFACT_DIR/opencode-run.jsonl"
: >"$log"
: >"$jsonl"
run_build_opencode() {
  verify_repair_run_opencode factory-build "$oc_model" "${1:-}" "$2" "$jsonl" "$log" "$worker_timeout"
}

# Bound the worker (#89): stop it before the job timeout, keeping a reserve for verification, the
# scan and the upload, so a stuck or looping worker still leaves its log, usage and patch.
worker_timeout=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - ${OC_VERIFY_RESERVE_SECONDS:-240} - SECONDS ))
[ "$worker_timeout" -ge 60 ] || worker_timeout=60
case "${OC_WORKER_TIMEOUT:-}" in '' | *[!0-9]*) ;; *) worker_timeout="$OC_WORKER_TIMEOUT" ;; esac
# #31: run metering (key-spend snapshot before/after, sanitized session exports for run end).
# Copies saved before the worker starts, so a worker edit to scripts/ can't change what runs.
meter_dir="$(mktemp -d)"
cp "$here/opencode-run-meter.sh" "$here/deepinfra-cost.sh" "$meter_dir/"
meter() { OC_METER_COST_SH="$meter_dir/deepinfra-cost.sh" bash "$meter_dir/opencode-run-meter.sh" "$@" || true; }
usage_metrics="$OC_ARTIFACT_DIR/usage-metrics.md"
refresh_usage_metrics() {
  local finalize="${1:-0}"
  if [ "$finalize" = 1 ]; then meter end .; else OC_METER_SKIP_KEY_SPEND=1 meter end .; fi
  bash "$here/opencode-capture-usage.sh" "$usage_metrics" >/dev/null || true
}
meter start .
oc_rc=0
run_build_opencode "" "$prompt" || oc_rc=$?
verify_repair_append_jsonl_to_log "$jsonl" "$log"
session_id="$(verify_repair_session_id_from_jsonl "$jsonl")"
if [ "$oc_rc" -eq 124 ] || [ "$oc_rc" -eq 137 ]; then
  echo "agent-run: worker stopped at the ${worker_timeout}s limit (#89); keeping what it produced" >&2
  printf '\n[harness] worker stopped at the %ss limit\n' "$worker_timeout" >>"$log"
elif [ "$oc_rc" -ne 0 ]; then
  echo "agent-run: opencode run exited non-zero; see opencode.log in artifacts" >&2
fi

# The spec file is the harness's exact copy, whatever the worker did to it (#75).
spec_note="not written (no approved spec)"
if [ -n "$spec_copy" ]; then
  spec_changed=no
  write_spec
  if [ "$spec_changed" = yes ]; then spec_note="${spec_path}: the worker changed it; restored the exact approved copy"
  else spec_note="${spec_path}: exact copy of the approved spec (unchanged by the worker)"; fi
fi

bash "$here/opencode-agent-stage-patch.sh" "${spec_copy:-}" "$spec_path" HEAD

refresh_usage_metrics 0

{
  echo "# OpenCode agent summary"
  echo
  echo "- Issue: #${OC_ISSUE_NUMBER}"
  echo "- Instruction: ${instruction}"
  echo "- Spec: ${spec_note_ctx}"
  echo "- Spec file: ${spec_note}"
  echo
  echo "## Git diff stat"
  git diff --cached --stat || true
  echo
  cat "$usage_metrics" 2>/dev/null || printf '%s\n\n%s\n' "## Token usage (opencode export)" "(not captured)"
} >"$OC_ARTIFACT_DIR/summary.md"

# Rewrite the meta file from the value read before the model ran (publish reads it).
printf 'spec_comment_id=%s\nspec_sha256=%s\nmodel_id=%s\n' "$spec_id" "${spec_sha:-none}" "$oc_model" >"$meta_file"
if [ -n "$spec_copy" ]; then cp "$spec_copy" "$OC_ARTIFACT_DIR/spec.md"; fi

# Worker narrative (model-written; publish labels it so) from the last labeled section of the log.
bash "$here/opencode-text-block.sh" note "$log" >"$OC_ARTIFACT_DIR/worker-note.md" || true


bash "$here/opencode-artifact-scan.sh" \
  "$OC_ARTIFACT_DIR/changes.patch" \
  "$OC_ARTIFACT_DIR/summary.md" \
  "$OC_ARTIFACT_DIR/usage-metrics.md" \
  "$OC_ARTIFACT_DIR/worker-note.md" \
  "$OC_ARTIFACT_DIR/spec.md" \
  "$OC_ARTIFACT_DIR/opencode.log" \
  "$OC_ARTIFACT_DIR/run-quality.md" \
  "$OC_ARTIFACT_DIR/run-quality.json"

# The harness's own spec file alone is not work.
if [ ! -s "$OC_ARTIFACT_DIR/changes.patch" ] || [ -z "$(git diff --cached --name-only | grep -vxF "$spec_path" || true)" ]; then
  echo "agent-run: no changes produced" >&2
  # Stuck turn: finish=length / high output tokens and zero file edits.
  # Session exports keep exact tokens.output; usage-metrics.md abbreviates as 8.4K / 32.2K.
  record_dir="${OC_RECORD_DIR:-${OC_ARTIFACT_DIR%/}-record}"
  session_dir="$record_dir/usage"
  cls="$(env -u GITHUB_OUTPUT python3 "$here/factory-classify-failure.py" --log "$log" --session-dir "$session_dir" 2>/dev/null || true)"
  if [ "$cls" = "error_class=repetition_loop" ] \
    || grep -qiE 'finish(=|_reason"?[[:space:]]*[:=][[:space:]]*"?)length|reason:[[:space:]]*"?length' "$log" \
    || grep -qiE 'output tokens:[[:space:]]*([0-9]+(\.[0-9]+)?[Kk]|[0-9,]{4,})|tokens_out[=:][[:space:]]*[0-9]{4,}' "$OC_ARTIFACT_DIR/usage-metrics.md" 2>/dev/null; then
    printf '%s\n' repetition_loop >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
    echo "agent-run: classified as repetition_loop (length/high output, zero edits)" >&2
  fi
  exit 1
fi

# Verification: the spec's commands, run by script in a sandbox after the model is done (#76).
verify_repair_attempts=0
run_harness_verification() {
  local budget=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - SECONDS ))
  local verify_timeout="${OC_VERIFY_TIMEOUT:-300}"
  if [ "$budget" -lt "$verify_timeout" ]; then verify_timeout="$budget"; fi
  bash "$here/opencode-verify.sh" --spec "${spec_copy:-}" --base . --patch "$OC_ARTIFACT_DIR/changes.patch" \
    --out "$OC_ARTIFACT_DIR/evidence.md" --timeout "$verify_timeout" \
    || echo "Verification run by the harness: not run (the verification helper failed)." >"$OC_ARTIFACT_DIR/evidence.md"
}

run_harness_verification

first_session_patch="$OC_ARTIFACT_DIR/first-session.patch"
cp "$OC_ARTIFACT_DIR/changes.patch" "$first_session_patch" 2>/dev/null || : >"$first_session_patch"
verify_repair_skipped_reason=""
if evidence_failed "$OC_ARTIFACT_DIR/evidence.md"; then
  if ! verify_repair_budget_ok; then
    verify_repair_skipped_reason="not enough agent job time left"
  elif ! verify_repair_cost_ok "$usage_metrics"; then
    verify_repair_skipped_reason="would exceed issue or run cost cap"
  elif [ -z "$session_id" ]; then
    verify_repair_skipped_reason="no OpenCode session id to continue"
  else
    verify_repair_attempts=1
    excerpt="$(verification_failure_excerpt "$OC_ARTIFACT_DIR/evidence.md")"
    repair_msg="$(verify_repair_prompt_suffix "$excerpt")"
    printf 'agent-run: verification failed; one repair attempt (continuing session %s)\n' "$session_id" | tee -a "$log" >&2
    printf '\n----- verify repair attempt (session %s) -----\n' "$session_id" >>"$log"
    worker_timeout=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - ${OC_VERIFY_RESERVE_SECONDS:-240} - SECONDS ))
    [ "$worker_timeout" -ge 60 ] || worker_timeout=60
    repair_rc=0
    verify_repair_with_half_step_config run_build_opencode "$session_id" "$repair_msg" || repair_rc=$?
    verify_repair_append_jsonl_to_log "$jsonl" "$log"
    [ "$repair_rc" -eq 0 ] || echo "agent-run: verify-repair opencode exited $repair_rc; see opencode.log" >&2
    if [ "$(git_state)" != "$git_before" ]; then
      echo "agent-run: .git/config or .git/info/attributes changed during repair; refusing" >&2
      printf '%s\n' verification_failed >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
      echo "Verification run by the harness: not run (git config changed during repair)." >"$OC_ARTIFACT_DIR/evidence.md"
      exit 1
    fi
    if [ -n "$spec_copy" ]; then
      [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" = "$spec_sha" ] || {
        echo "agent-run: the saved spec copy changed during repair; refusing" >&2
        exit 1
      }
      spec_changed=no
      write_spec
      cp "$spec_copy" "$OC_ARTIFACT_DIR/spec.md"
    fi
    printf 'spec_comment_id=%s\nspec_sha256=%s\nmodel_id=%s\n' "$spec_id" "${spec_sha:-none}" "$oc_model" >"$meta_file"
    bash "$here/opencode-agent-stage-patch.sh" "${spec_copy:-}" "$spec_path" HEAD
    if ! verify_repair_test_patch_ok HEAD "$first_session_patch" "$OC_ARTIFACT_DIR/changes.patch"; then
      echo "agent-run: verify-repair illegally edited pre-existing tests; refusing" >&2
      printf '%s\n' verification_failed >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
      write_verification_failure_note "$OC_ARTIFACT_DIR/evidence.md" "$OC_ARTIFACT_DIR/verification-failure-note.txt" \
        "repair changed pre-existing tests (see verify-repair-test-guard heuristic)"
      exit 1
    fi
    refresh_usage_metrics 0
    bash "$here/opencode-text-block.sh" note "$log" >"$OC_ARTIFACT_DIR/worker-note.md" || true
  {
    echo "# OpenCode agent summary"
    echo
    echo "- Issue: #${OC_ISSUE_NUMBER}"
    echo "- Instruction: ${instruction}"
    echo "- Spec: ${spec_note_ctx}"
    echo "- Spec file: ${spec_note}"
    echo "- Verification repair: one continued OpenCode session after a failed Verification (see opencode.log)"
    echo
    echo "## Git diff stat"
    git diff --cached --stat || true
    echo
    cat "$usage_metrics" 2>/dev/null || printf '%s\n\n%s\n' "## Token usage (opencode export)" "(not captured)"
  } >"$OC_ARTIFACT_DIR/summary.md"
    run_harness_verification
  fi
fi
if evidence_failed "$OC_ARTIFACT_DIR/evidence.md" && [ -n "$verify_repair_skipped_reason" ]; then
  echo "agent-run: verification failed; skipping repair (${verify_repair_skipped_reason})" >&2
fi

persist_verify_repair_attempts "$verify_repair_attempts"
refresh_usage_metrics 1
record_dir="${OC_RECORD_DIR:-${OC_ARTIFACT_DIR%/}-record}"
quality_dir="$record_dir/usage"
record_agent_wall_seconds
python3 "$here/opencode-run-quality.py" --session-dir "$quality_dir" --record-dir "$record_dir" --role build \
  ${spec_copy:+--spec "$spec_copy"} --patch "$OC_ARTIFACT_DIR/changes.patch" \
  --out-md "$OC_ARTIFACT_DIR/run-quality.md" --out-json "$OC_ARTIFACT_DIR/run-quality.json" \
  >/dev/null || true
[ -f "$OC_ARTIFACT_DIR/run-quality.md" ] || printf '%s\n' '## Run quality (session)' '' '(not measured)' >"$OC_ARTIFACT_DIR/run-quality.md"
[ -f "$OC_ARTIFACT_DIR/run-quality.json" ] || printf '%s\n' '{"session":{"notes":"not measured","session_good":false}}' >"$OC_ARTIFACT_DIR/run-quality.json"

[ -z "$spec_copy" ] || rm -f "$spec_copy"
bash "$here/opencode-artifact-scan.sh" "$OC_ARTIFACT_DIR/evidence.md"

if verification_unacceptable_after_repair "$OC_ARTIFACT_DIR/evidence.md" "$verify_repair_attempts"; then
  printf '%s\n' verification_failed >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
  write_verification_failure_note "$OC_ARTIFACT_DIR/evidence.md" "$OC_ARTIFACT_DIR/verification-failure-note.txt"
  if [ -n "${GITHUB_OUTPUT:-}" ] && [ -f "$OC_ARTIFACT_DIR/verification-failure-note.txt" ]; then
    {
      echo 'verification_failure_excerpt<<VFEOF'
      head -c 3000 "$OC_ARTIFACT_DIR/verification-failure-note.txt"
      echo VFEOF
    } >>"$GITHUB_OUTPUT"
  fi
  echo "agent-run: harness verification failed; no PR" >&2
  exit 1
fi

echo "agent-run: artifacts ready in $OC_ARTIFACT_DIR"
