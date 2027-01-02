#!/usr/bin/env bash
# PR check: holds every PR body to a few factory rules. Script only: no model, no spend.
#
# Input (env vars, or a file path as an argument, so you can run it locally):
#   PR_BODY    PR description            (or: scripts/pr-check.sh body.md [files.txt])
#   PR_FILES   changed paths, one per line
#   PR_AUTHOR  PR author login           (optional)
#   PR_BRANCH  PR head branch            (optional)
#
# Fails when:
#   1. there's no "Closes #N" or "Refs #N" line (skipped for Dependabot PR authors);
#   2. the PR is agent-written and has no "AI disclosure:" line naming a harness and a model
#      (skipped for Dependabot PR authors).
#      Agent-written = the body mentions "AI disclosure", or the author ends in [bot],
#      or the branch starts with cursor/. Accepted forms:
#        AI disclosure: harness <name>; model <model ID>
#        or the PR template's "Tools used: <...>" and "Model(s) used: <...>" lines, both filled in;
#   3. the body mentions "Local open-weights" or "DeepInfra" and has no "Cost:" line with a "$"
#      amount or the words "not measured".
#   4. Factory Actions run PR (see below): missing or empty required factory-run block fields.
#   5. Harness Verification evidence in the PR body shows FAIL (issue #161): a
#      <!-- factory-verification:start --> ... <!-- factory-verification:end --> block, a
#      "### Verification" / Evidence verification section, or a fenced harness log with
#      Result: FAIL or a test "Results: N passed, M failed" where M > 0.
#
# Factory Actions run PR (rule 4), detected deterministically when either:
#   - the factory-run start HTML marker (added by factory-run-end.sh when filling the block; the empty
#     PR template does not include it) sits alone on its own line. A mention in prose or a code span
#     does not count; or
#   - the AI disclosure line names harness opencode-actions (vision §7 standard PR).
# HTML comments are stripped before rules 1-4 read the body, so unfilled template placeholders
# (e.g. "AI disclosure: harness <!-- ... -->", "Cost: <!-- ... -->") never satisfy a rule.
# Fenced code blocks (``` ... ```) are stripped too: pasted evidence or a worker note inside a
# fence can't stand in for a missing fact line.
# Human PRs, Cursor cloud agent PRs without those markers, and legacy agent PRs do not trigger rule 4.
# When triggered, the body must include non-empty: Run ID, Tokens in / cached / out, Predicted cost ($),
# Actual cost ($), Gate, and a spec path `factory/specs/issue-<N>.md` (matches run record fields run_id,
# tokens_in/tokens_cached/tokens_out, predicted_cost_usd, actual_cost_usd, gate, spec_path).
#
# Warns (doesn't fail) when the PR changes .factory/DECISIONS.md, .github/workflows/,
# or this script, so the human looks closer.
set -euo pipefail

if [ $# -ge 1 ]; then PR_BODY="$(cat "$1")"; fi
if [ $# -ge 2 ]; then PR_FILES="$(cat "$2")"; fi
body="${PR_BODY:-}"
files="${PR_FILES:-}"
author="${PR_AUTHOR:-}"
branch="${PR_BRANCH:-}"

dependabot=no
case "$author" in
  dependabot\[bot\]|app/dependabot) dependabot=yes ;;
esac

# Plain lines: drop HTML comments (template placeholders, even multi-line), fenced code blocks
# (pasted command output or model text must never satisfy a rule, #76), **bold** markers, and
# leading list or quote marks.
plain="$(printf '%s\n' "$body" | tr -d '\r' | perl -0pe 's/<!--.*?-->//gs; s/^[ \t]*```[^\n]*\n.*?^[ \t]*```[ \t]*$//gms' | sed -E 's/\*\*//g; s/^[[:space:]]*([-*>][[:space:]]+)*//')"

errors=0
fail() { echo "FAIL: $1"; [ -n "${GITHUB_ACTIONS:-}" ] && echo "::error title=PR check::$1"; errors=$((errors + 1)); }
warn() { echo "WARN: $1"; [ -n "${GITHUB_ACTIONS:-}" ] && echo "::warning title=PR check::$1"; return 0; }
has()  { grep -qiE "$1" <<<"$plain"; }
# Exact line match on the raw body (comments kept), ignoring CR and surrounding whitespace.
has_line() { tr -d '\r' <<<"$body" | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//' | grep -qxF "$1"; }

# 1. Issue link (Dependabot owns the PR body; it won't keep Closes/Refs #N)
if [ "$dependabot" != yes ]; then
  if ! has '(^|[^[:alnum:]])(closes|refs) #[0-9]+'; then
    fail 'No "Closes #N" or "Refs #N" in the PR body.'
  fi
fi

# 2. AI disclosure for agent-written PRs (Dependabot is not a factory agent PR)
if [ "$dependabot" != yes ]; then
  agent=no
  if has 'AI disclosure' || [[ "$author" == *"[bot]" ]] || [[ "$branch" == cursor/* ]]; then agent=yes; fi
  if [ "$agent" = yes ]; then
    one_line='^AI disclosure:.*harness[: ]+[^ ;,].*model[: ]+[^ ;,]'
    template='^Tools used[^:]*:[[:space:]]*[^[:space:]<]'
    template_model='^Model\(s\) used[^:]*:[[:space:]]*[^[:space:]<]'
    if ! has "$one_line" && ! { has "$template" && has "$template_model"; }; then
      fail 'Agent-written PR needs "AI disclosure: harness <name>; model <model ID>".'
    fi
  fi
fi

# 3. Cost line for Local open-weights runs (and factory runs that mention DeepInfra)
if has 'local open-weights|deepinfra' && ! has '^Cost:.*[$][0-9]' && ! has '^Cost:.*not measured'; then
  fail 'Local open-weights PR needs a "Cost:" line with a $ amount (e.g. "Cost: $0.04 on DeepInfra") or "not measured".'
fi

# 4. Factory Actions run block (opencode-actions harness or factory-run HTML markers)
factory_run=no
if has_line '<!-- factory-run:start -->' || has '^AI disclosure:.*harness[[:space:]]+opencode-actions'; then
  factory_run=yes
fi
if [ "$factory_run" = yes ]; then
  if ! has '^Run ID:[[:space:]]*[^[:space:]]'; then
    fail 'Factory run PR needs a non-empty "Run ID:" line (run record run_id).'
  fi
  if ! has '^Tokens in / cached / out:[[:space:]]*[0-9]'; then
    fail 'Factory run PR needs "Tokens in / cached / out:" with token counts (run record tokens_in, tokens_cached, tokens_out).'
  fi
  if has '^Predicted cost:' && ! has '^Predicted cost:.*([$][0-9]|not predicted|n/a)'; then
    fail 'Factory run PR "Predicted cost:" must be a $ amount, "not predicted", or "n/a".'
  fi
  if ! has '^Actual cost:.*[$][0-9]'; then
    fail 'Factory run PR needs "Actual cost:" with a $ amount (run record actual_cost_usd).'
  fi
  if ! has '^Gate:[[:space:]]*[^[:space:]]'; then
    fail 'Factory run PR needs a non-empty "Gate:" line (run record gate).'
  fi
  if ! has 'factory/specs/issue-[0-9]+\.md'; then
    fail 'Factory run PR needs a spec link to factory/specs/issue-<N>.md (run record spec_path).'
  fi
fi

# 5. Harness Verification evidence must not report failure (#161)
# Read the raw body (fences and HTML markers kept); rule 1-4 use $plain with those stripped.
verification_blob="$(
  tr -d '\r' <<<"$body" | perl -0pe '
    my $b = $_;
    my @chunks;
    while ($b =~ /<!--\s*factory-verification:start\s*-->\s*(.*?)\s*<!--\s*factory-verification:end\s*-->/gs) {
      push @chunks, $1;
    }
  while ($b =~ /^#{1,3}[ \t]+Evidence: verification output\b.*?\n(.*?)(?=^#{1,3}[ \t]|\z)/gms) {
      push @chunks, $1;
    }
    while ($b =~ /^Verification output \(run by the harness[^\n]*\n(.*?)(?=^#{1,3}[ \t]|\z)/gms) {
      push @chunks, $1;
    }
    while ($b =~ /^###[ \t]+Verification\b.*?\n(.*?)(?=^#{1,3}[ \t]|\z)/gms) {
      push @chunks, $1;
    }
    print join("\n---\n", @chunks);
  '
)"
if [ -n "$verification_blob" ]; then
  v_fail=no
  if grep -qE '^Result: FAIL' <<<"$verification_blob"; then v_fail=yes; fi
  if grep -qE 'Results: [0-9]+ passed, [1-9][0-9]* failed' <<<"$verification_blob"; then v_fail=yes; fi
  if grep -qE '^verify: FAIL' <<<"$verification_blob"; then v_fail=yes; fi
  if [ "$v_fail" = yes ]; then
    fail 'Harness Verification evidence shows FAIL (fix verification or push an /oc fix run).'
  fi
fi

# 6. File-scope vs the spec Files list (#364). Default warn; FACTORY_FILE_SCOPE_MODE=fail
# (or .factory/file-scope.yml mode: fail) turns extras into a hard fail. Skipped when the
# PR file list or the committed spec is missing (human PRs, fixture runs with no files).
pr_check_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
file_scope_py=""
for cand in "$pr_check_dir/factory-file-scope.py" "$pr_check_dir/scripts/factory-file-scope.py" \
  "scripts/factory-file-scope.py"; do
  if [ -f "$cand" ]; then file_scope_py="$cand"; break; fi
done
if [ -n "$file_scope_py" ] && [ -n "${files:-}" ]; then
  spec_issue="$(printf '%s\n' "$plain" | sed -nE 's/.*(closes|refs) #([0-9]+).*/\2/ip' | sed -n '1p')"
  spec_path=""
  if [ -n "$spec_issue" ] && [ -f "factory/specs/issue-${spec_issue}.md" ]; then
    spec_path="factory/specs/issue-${spec_issue}.md"
  fi
  if [ -n "$spec_path" ]; then
    files_tmp="$(mktemp)"
    printf '%s\n' "$files" >"$files_tmp"
    set +e
    scope_out="$(python3 "$file_scope_py" --spec "$spec_path" --files "$files_tmp" --issue "$spec_issue" 2>&1)"
    scope_rc=$?
    set -e
    rm -f "$files_tmp"
    if printf '%s\n' "$scope_out" | grep -q '^WARNING:'; then
      warn "$(printf '%s\n' "$scope_out" | sed -n 's/^WARNING: //p' | head -n 1)"
      if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
        printf 'WARNING: %s\n' "$(printf '%s\n' "$scope_out" | sed -n 's/^WARNING: //p' | head -n 1)" >>"$GITHUB_STEP_SUMMARY"
      fi
    fi
    if [ "$scope_rc" -ne 0 ]; then
      fail "$(printf '%s\n' "$scope_out" | sed -n 's/^FAIL: //p' | head -n 1)"
    fi
  fi
fi

# Warnings: paths the human should look at closely
while IFS= read -r f; do
  case "$f" in
    .factory/DECISIONS.md) warn "Changes .factory/DECISIONS.md: check the entry matches what was decided." ;;
    .github/workflows/*)   warn "Changes $f: CI changes need a careful human look." ;;
    scripts/pr-check.sh)   warn "Changes the PR check itself: review it before trusting this result." ;;
  esac
done <<<"$files"

if [ "$errors" -gt 0 ]; then
  echo "PR check: $errors problem(s). Edit the PR body to fix them; the check reruns on edit."
  exit 1
fi
echo "PR check: passed."
