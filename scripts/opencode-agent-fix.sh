#!/usr/bin/env bash
# Job A helper for /oc fix: run OpenCode on the PR head checkout, emit a patch relative to that
# head plus summary and worker note. No GitHub token at all. Trusted scripts come from this
# script's own checkout (the default branch); the worker runs in OC_PR_DIR (the PR head).
# --print-prompt: build and print the prompt, then exit (tests; no key, no opencode).
set -euo pipefail

print_only=no
if [ "${1:-}" = "--print-prompt" ]; then print_only=yes; fi

: "${OC_INSTRUCTION:?OC_INSTRUCTION is required}"
: "${OC_ARTIFACT_DIR:?OC_ARTIFACT_DIR is required}"
: "${OC_PR_DIR:?OC_PR_DIR is required (PR head checkout)}"
if [ "$print_only" = no ]; then : "${DEEPINFRA_API_KEY:?DEEPINFRA_API_KEY is required}"; fi

trusted="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export FACTORY_TEMPLATE_DIR="${FACTORY_TEMPLATE_DIR:-$trusted}"
export OPENCODE_CONFIG="${OPENCODE_CONFIG:-$trusted/opencode.json}"
# #92: the model is exactly what run start routed for the linked issue's spec, passed by the
# workflow as OC_MODEL. Checked against the default branch's models.yaml (never the PR head's).
oc_model=''
if [ "$print_only" = no ]; then
  : "${OC_MODEL:?OC_MODEL is required (model_id output of the run-start step)}"
  python3 "$trusted/scripts/factory-check-model.py" --models "$trusted/.factory/models.yaml" "$OC_MODEL" \
    || { echo "agent-fix: OC_MODEL is not a deepinfra model listed in .factory/models.yaml; refusing" >&2; exit 1; }
  oc_model="$OC_MODEL"
fi
scan="$trusted/scripts/opencode-artifact-scan.sh"
mkdir -p "$OC_ARTIFACT_DIR"
OC_ARTIFACT_DIR="$(cd "$OC_ARTIFACT_DIR" && pwd)"

# Facts from scripts/opencode-build-fix-context.py, read now (before the model runs).
meta_file="$OC_ARTIFACT_DIR/fix-meta.txt"
[ -f "$meta_file" ] || { echo "agent-fix: fix-meta.txt missing (context step did not run)" >&2; exit 1; }
meta() { sed -n "s/^$1=//p" "$meta_file" | head -n 1; }
pr_number="$(meta pr_number)"; issue_number="$(meta issue_number)"
head_sha="$(meta head_sha)"; head_ref="$(meta head_ref)"; owner_comments="$(meta owner_comments)"
spec_id="$(meta spec_comment_id)"; spec_sha="$(meta spec_sha256)"
case "$pr_number$issue_number" in '' | *[!0-9]*) echo "agent-fix: bad PR/issue number in meta" >&2; exit 1 ;; esac
[[ "$head_sha" =~ ^[0-9a-f]{40}$ ]] || { echo "agent-fix: bad head_sha in meta" >&2; exit 1; }
[[ "$head_ref" =~ ^oc/issue-[0-9]+-[0-9]+$ ]] || { echo "agent-fix: bad head_ref in meta" >&2; exit 1; }
case "$owner_comments" in '' | *[!0-9]*) owner_comments=0 ;; esac
case "$spec_id" in '' | *[!0-9]*) spec_id=none ;; esac
spec_path="factory/specs/issue-${issue_number}.md"
# Exact approved spec (#75), read now into a file outside the artifact dir and both worktrees.
spec_copy=''
if [ "$spec_id" != none ]; then
  spec_copy="$(mktemp)"
  cp "$OC_ARTIFACT_DIR/spec.md" "$spec_copy" 2>/dev/null || { echo "agent-fix: spec.md missing for spec comment $spec_id" >&2; exit 1; }
  [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" = "$spec_sha" ] || { echo "agent-fix: spec.md does not match spec_sha256; refusing" >&2; exit 1; }
fi

# Instruction = text after a leading "/oc fix" (whole word). Body arrives via env only.
instruction="${OC_INSTRUCTION#"${OC_INSTRUCTION%%[![:space:]]*}"}"
case "$instruction" in
  '/oc fix' | '/oc fix'[[:space:]]*) instruction="${instruction#/oc fix}" ;;
  *) echo "agent-fix: comment does not start with '/oc fix'" >&2; exit 1 ;;
esac
instruction="${instruction#"${instruction%%[![:space:]]*}"}"
if [ -z "$instruction" ]; then
  if [ "$owner_comments" -eq 0 ]; then
    echo "agent-fix: no instruction after /oc fix and no owner review comments since the last push" >&2
    exit 1
  fi
  instruction="Address the owner review comments in the PR context above."
fi

unset GITHUB_TOKEN GH_TOKEN ACTIONS_ID_TOKEN_REQUEST_TOKEN ACTIONS_ID_TOKEN_REQUEST_URL || true
if [ -n "${GH_TOKEN:-}${GITHUB_TOKEN:-}" ]; then
  echo "agent-fix: a GitHub token is still set; refusing to run the agent" >&2
  exit 1
fi

cd "$OC_PR_DIR"
actual_head="$(git rev-parse HEAD)"
if [ "$actual_head" != "$head_sha" ]; then
  echo "agent-fix: checkout is at ${actual_head:0:12}, context says ${head_sha:0:12}; refusing" >&2
  exit 1
fi
# The PR head must not bring a different OpenCode config. Missing opencode.json is fine:
# the harness points OpenCode at the trusted template via OPENCODE_CONFIG.
if [ -e opencode.json ] && ! cmp -s "$trusted/opencode.json" opencode.json; then
  echo "agent-fix: PR head opencode.json differs from the default branch; refusing" >&2
  exit 1
fi
if [ -e .opencode ]; then
  echo "agent-fix: PR head has .opencode/; refusing" >&2
  exit 1
fi

# Snapshot local git config before the model runs: a planted filter/hook would run on git add.
git_state() { { cat .git/config; cat .git/info/attributes 2>/dev/null || true; } | sha256sum; }
git_before="$(git_state)"

context="$(cat "$OC_ARTIFACT_DIR/fix-context.md")"
if [ -n "$spec_copy" ]; then
  spec_rule="${spec_path} is the harness's exact copy of the owner's approved spec comment. Do not
edit, copy or delete it, even if a review comment points at it: after you finish, the harness
rewrites it from the approved comment, so it always matches the approved text exactly."
else
  spec_rule="No approved spec was found for the linked issue. Do not create or edit ${spec_path}."
fi

export CI=true
export OPENCODE_CLIENT=cli
if [ -f "$OPENCODE_CONFIG" ]; then
  OPENCODE_CONFIG_CONTENT="$(python3 -c 'import json,sys; print(json.dumps(json.load(open(sys.argv[1], encoding="utf-8"))))' "$OPENCODE_CONFIG")"
  export OPENCODE_CONFIG_CONTENT
fi

static_prefix="$(bash "$trusted/scripts/opencode-prompt.sh" fix)"
prompt="${static_prefix}
Pull request: #${pr_number} (issue #${issue_number}), branch ${head_ref}

${spec_rule}

<pr-context>
${context}
=== END ISSUE CONTEXT ===
</pr-context>

Owner instruction (from /oc fix comment):
${instruction}
"

if [ "$print_only" = yes ]; then
  printf '%s\n' "$prompt"
  exit 0
fi

export OC_AGENT_JOB_START_SECONDS="${SECONDS}"
# shellcheck source=opencode-verify-repair.sh
source "$trusted/scripts/opencode-verify-repair.sh"

log="$OC_ARTIFACT_DIR/opencode.log"
jsonl="$OC_ARTIFACT_DIR/opencode-run.jsonl"
: >"$log"
: >"$jsonl"
run_fix_opencode() {
  verify_repair_run_opencode factory-fix "$oc_model" "${1:-}" "$2" "$jsonl" "$log" "$worker_timeout"
}
# Bound the worker (#89): stop it before the job timeout, keeping a reserve for verification, the
# scan and the upload, so a stuck or looping worker still leaves its log, usage and patch.
worker_timeout=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - ${OC_VERIFY_RESERVE_SECONDS:-240} - SECONDS ))
[ "$worker_timeout" -ge 60 ] || worker_timeout=60
case "${OC_WORKER_TIMEOUT:-}" in '' | *[!0-9]*) ;; *) worker_timeout="$OC_WORKER_TIMEOUT" ;; esac
# #31: run metering (key-spend snapshot before/after, sanitized session exports for run end).
# Copies saved before the worker starts, so a worker edit to scripts/ can't change what runs.
meter_dir="$(mktemp -d)"
cp "$trusted/scripts/opencode-run-meter.sh" "$trusted/scripts/deepinfra-cost.sh" "$meter_dir/"
meter() { OC_METER_COST_SH="$meter_dir/deepinfra-cost.sh" bash "$meter_dir/opencode-run-meter.sh" "$@" || true; }
usage_metrics="$OC_ARTIFACT_DIR/usage-metrics.md"
refresh_usage_metrics() {
  local finalize="${1:-0}"
  if [ "$finalize" = 1 ]; then meter end .; else OC_METER_SKIP_KEY_SPEND=1 meter end .; fi
  bash "$trusted/scripts/opencode-capture-usage.sh" "$usage_metrics" >/dev/null || true
}
meter start .
oc_rc=0
run_fix_opencode "" "$prompt" || oc_rc=$?
verify_repair_append_jsonl_to_log "$jsonl" "$log"
session_id="$(verify_repair_session_id_from_jsonl "$jsonl")"
if [ "$oc_rc" -eq 124 ] || [ "$oc_rc" -eq 137 ]; then
  echo "agent-fix: worker stopped at the ${worker_timeout}s limit (#89); keeping what it produced" >&2
  printf '\n[harness] worker stopped at the %ss limit\n' "$worker_timeout" >>"$log"
elif [ "$oc_rc" -ne 0 ]; then
  echo "agent-fix: opencode run exited non-zero; see opencode.log in artifacts" >&2
fi

# Patch relative to the PR head. Refuse if the worker changed local git config; hooks, external
# diff and textconv stay off (publish re-scans with its own pristine scan anyway).
if [ "$(git_state)" != "$git_before" ]; then
  echo "agent-fix: .git/config or .git/info/attributes changed during the run; refusing" >&2
  exit 1
fi
# The spec file is always the exact approved copy, whatever the worker or the earlier run did (#75).
spec_note="not touched (no approved spec)"
if [ -n "$spec_copy" ]; then
  [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" = "$spec_sha" ] || { echo "agent-fix: the saved spec copy changed during the run; refusing" >&2; exit 1; }
  mkdir -p "$(dirname "$spec_path")"
  if [ -f "$spec_path" ] && [ ! -L "$spec_path" ] && cmp -s "$spec_copy" "$spec_path"; then
    spec_note="${spec_path}: exact copy of the approved spec"
  else
    rm -f "$spec_path"; cp "$spec_copy" "$spec_path"
    spec_note="${spec_path}: restored the exact approved copy (the branch or the worker had changed it)"
  fi
fi
g() { git -c core.hooksPath=/dev/null --no-pager "$@"; }
bash "$trusted/scripts/opencode-agent-stage-patch.sh" "${spec_copy:-}" "$spec_path" "$head_sha"
g diff --cached --binary --no-ext-diff --no-textconv "$head_sha" >"$OC_ARTIFACT_DIR/changes.patch" || true

refresh_usage_metrics 0

# Worker note: the last "## What I changed and why" section of the log, ANSI stripped, capped.
note="$OC_ARTIFACT_DIR/worker-note.md"
bash "$trusted/scripts/opencode-text-block.sh" note "$log" >"$note" || true
[ -s "$note" ] || echo "(the worker did not write a labeled note)" >"$note"

{
  echo "# OpenCode fix summary"
  echo
  echo "- PR: #${pr_number} (${head_ref} @ ${head_sha:0:12}); issue #${issue_number}"
  echo "- Instruction: ${instruction}"
  echo "- Owner review comments in context: ${owner_comments}; spec: ${spec_id}"
  echo "- Spec file: ${spec_note}"
  echo
  echo "## Git diff stat"
  g diff --cached --stat "$head_sha" || true
  echo
  cat "$usage_metrics" 2>/dev/null || printf '%s\n\n%s\n' "## Token usage (opencode export)" "(not captured)"
} >"$OC_ARTIFACT_DIR/summary.md"

# Rewrite meta from the values read before the model ran (publish reads it).
printf 'pr_number=%s\nissue_number=%s\nhead_ref=%s\nhead_sha=%s\nspec_comment_id=%s\nspec_sha256=%s\nowner_comments=%s\nmodel_id=%s\n' \
  "$pr_number" "$issue_number" "$head_ref" "$head_sha" "$spec_id" "${spec_sha:-none}" "$owner_comments" "$oc_model" >"$meta_file"
if [ -n "$spec_copy" ]; then cp "$spec_copy" "$OC_ARTIFACT_DIR/spec.md"; fi

# #102: scripts on the default branch (trusted template HEAD), so the scan lets the fix edit only
# scripts this PR added. Written by the harness from its own checkout, never from the PR head.
base_scripts="$(mktemp)"
# shellcheck source=factory-trusted-git.sh
source "$trusted/scripts/factory-trusted-git.sh"
factory_trusted_ls_tree_scripts "$base_scripts"
[ -s "$base_scripts" ] || { echo "agent-fix: could not list the default branch scripts" >&2; exit 1; }
bash "$scan" --base-scripts "$base_scripts" \
  "$OC_ARTIFACT_DIR/changes.patch" \
  "$OC_ARTIFACT_DIR/summary.md" \
  "$OC_ARTIFACT_DIR/worker-note.md" \
  "$OC_ARTIFACT_DIR/usage-metrics.md" \
  "$OC_ARTIFACT_DIR/spec.md" \
  "$OC_ARTIFACT_DIR/opencode.log" \
  "$OC_ARTIFACT_DIR/run-quality.md" \
  "$OC_ARTIFACT_DIR/run-quality.json"

if [ ! -s "$OC_ARTIFACT_DIR/changes.patch" ]; then
  echo "agent-fix: no changes produced" >&2
  record_dir="${OC_RECORD_DIR:-${OC_ARTIFACT_DIR%/}-record}"
  session_dir="$record_dir/usage"
  cls="$(env -u GITHUB_OUTPUT python3 "$trusted/scripts/factory-classify-failure.py" --log "$log" --session-dir "$session_dir" 2>/dev/null || true)"
  if [ "$cls" = "error_class=repetition_loop" ] \
    || grep -qiE 'finish(=|_reason"?[[:space:]]*[:=][[:space:]]*"?)length|reason:[[:space:]]*"?length' "$log" \
    || grep -qiE 'output tokens:[[:space:]]*([0-9]+(\.[0-9]+)?[Kk]|[0-9,]{4,})|tokens_out[=:][[:space:]]*[0-9]{4,}' "$OC_ARTIFACT_DIR/usage-metrics.md" 2>/dev/null; then
    printf '%s\n' repetition_loop >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
    echo "agent-fix: classified as repetition_loop (length/high output, zero edits)" >&2
  fi
  exit 1
fi

# Verification on the fixed branch (PR head + this patch), run by script in a sandbox (#80).
verify_repair_attempts=0
run_harness_verification() {
  local budget=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - SECONDS ))
  local verify_timeout="${OC_VERIFY_TIMEOUT:-300}"
  if [ "$budget" -lt "$verify_timeout" ]; then verify_timeout="$budget"; fi
  bash "$trusted/scripts/opencode-verify.sh" --spec "${spec_copy:-}" --base . --patch "$OC_ARTIFACT_DIR/changes.patch" \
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
    printf 'agent-fix: verification failed; one repair attempt (continuing session %s)\n' "$session_id" | tee -a "$log" >&2
    printf '\n----- verify repair attempt (session %s) -----\n' "$session_id" >>"$log"
    worker_timeout=$(( ${OC_AGENT_BUDGET_SECONDS:-720} - ${OC_VERIFY_RESERVE_SECONDS:-240} - SECONDS ))
    [ "$worker_timeout" -ge 60 ] || worker_timeout=60
    repair_rc=0
    verify_repair_with_half_step_config run_fix_opencode "$session_id" "$repair_msg" || repair_rc=$?
    verify_repair_append_jsonl_to_log "$jsonl" "$log"
    [ "$repair_rc" -eq 0 ] || echo "agent-fix: verify-repair opencode exited $repair_rc; see opencode.log" >&2
    if [ "$(git_state)" != "$git_before" ]; then
      echo "agent-fix: .git/config or .git/info/attributes changed during repair; refusing" >&2
      printf '%s\n' verification_failed >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
      echo "Verification run by the harness: not run (git config changed during repair)." >"$OC_ARTIFACT_DIR/evidence.md"
      exit 1
    fi
    if [ -n "$spec_copy" ]; then
      [ "$(sha256sum <"$spec_copy" | cut -d' ' -f1)" = "$spec_sha" ] || { echo "agent-fix: the saved spec copy changed during repair; refusing" >&2; exit 1; }
      mkdir -p "$(dirname "$spec_path")"
      rm -f "$spec_path"; cp "$spec_copy" "$spec_path"
      cp "$spec_copy" "$OC_ARTIFACT_DIR/spec.md"
    fi
    printf 'pr_number=%s\nissue_number=%s\nhead_ref=%s\nhead_sha=%s\nspec_comment_id=%s\nspec_sha256=%s\nowner_comments=%s\nmodel_id=%s\n' \
      "$pr_number" "$issue_number" "$head_ref" "$head_sha" "$spec_id" "${spec_sha:-none}" "$owner_comments" "$oc_model" >"$meta_file"
    bash "$trusted/scripts/opencode-agent-stage-patch.sh" "${spec_copy:-}" "$spec_path" "$head_sha"
    g diff --cached --binary --no-ext-diff --no-textconv "$head_sha" >"$OC_ARTIFACT_DIR/changes.patch" || true
    if ! verify_repair_test_patch_ok "$head_sha" "$first_session_patch" "$OC_ARTIFACT_DIR/changes.patch"; then
      echo "agent-fix: verify-repair illegally edited pre-existing tests; refusing" >&2
      printf '%s\n' verification_failed >"$OC_ARTIFACT_DIR/agent-failure-reason.txt"
      write_verification_failure_note "$OC_ARTIFACT_DIR/evidence.md" "$OC_ARTIFACT_DIR/verification-failure-note.txt" \
        "repair changed pre-existing tests (see verify-repair-test-guard heuristic)"
      exit 1
    fi
    refresh_usage_metrics 0
    bash "$trusted/scripts/opencode-text-block.sh" note "$log" >"$note" || true
    {
      echo "# OpenCode fix summary"
      echo
      echo "- PR: #${pr_number} (${head_ref} @ ${head_sha:0:12}); issue #${issue_number}"
      echo "- Instruction: ${instruction}"
      echo "- Owner review comments in context: ${owner_comments}; spec: ${spec_id}"
      echo "- Spec file: ${spec_note}"
      echo "- Verification repair: one continued OpenCode session after a failed Verification (see opencode.log)"
      echo
      echo "## Git diff stat"
      g diff --cached --stat "$head_sha" || true
      echo
      cat "$usage_metrics" 2>/dev/null || printf '%s\n\n%s\n' "## Token usage (opencode export)" "(not captured)"
    } >"$OC_ARTIFACT_DIR/summary.md"
    run_harness_verification
  fi
fi
if evidence_failed "$OC_ARTIFACT_DIR/evidence.md" && [ -n "$verify_repair_skipped_reason" ]; then
  echo "agent-fix: verification failed; skipping repair (${verify_repair_skipped_reason})" >&2
fi

persist_verify_repair_attempts "$verify_repair_attempts"
refresh_usage_metrics 1
record_dir="${OC_RECORD_DIR:-${OC_ARTIFACT_DIR%/}-record}"
quality_dir="$record_dir/usage"
record_agent_wall_seconds
python3 "$trusted/scripts/opencode-run-quality.py" --session-dir "$quality_dir" --record-dir "$record_dir" --role fix \
  ${spec_copy:+--spec "$spec_copy"} --patch "$OC_ARTIFACT_DIR/changes.patch" \
  --out-md "$OC_ARTIFACT_DIR/run-quality.md" --out-json "$OC_ARTIFACT_DIR/run-quality.json" \
  >/dev/null || true
[ -f "$OC_ARTIFACT_DIR/run-quality.md" ] || printf '%s\n' '## Run quality (session)' '' '(not measured)' >"$OC_ARTIFACT_DIR/run-quality.md"
[ -f "$OC_ARTIFACT_DIR/run-quality.json" ] || printf '%s\n' '{"session":{"notes":"not measured","session_good":false}}' >"$OC_ARTIFACT_DIR/run-quality.json"

[ -z "$spec_copy" ] || rm -f "$spec_copy"
bash "$scan" "$OC_ARTIFACT_DIR/evidence.md"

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
  echo "agent-fix: harness verification failed; no commit" >&2
  exit 1
fi

echo "agent-fix: artifacts ready in $OC_ARTIFACT_DIR"
