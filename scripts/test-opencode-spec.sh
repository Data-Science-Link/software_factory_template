#!/usr/bin/env bash
# Offline tests for /oc spec (#78): model choice and cost guard, the read-only worker run with a
# fake `opencode`, draft extraction and checks, the publish step with a fake `gh`, the approval
# helper, and the build workflow's refusal of "/oc spec". No network, no tokens.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
if ! "$py" -c "import yaml" 2>/dev/null; then
  echo "PyYAML is required (pip install -r requirements-factory.txt, or set FACTORY_PYTHON)." >&2
  exit 2
fi
work="$(mktemp -d)"
trap '[ -n "${KEEP_WORK:-}" ] || rm -rf "$work"' EXIT
export GIT_CONFIG_GLOBAL="$work/gitconfig"; : >"$GIT_CONFIG_GLOBAL"
export GIT_CONFIG_NOSYSTEM=1
git config --global user.name t; git config --global user.email t@t
unset GITHUB_OUTPUT GITHUB_STEP_SUMMARY GH_TOKEN GITHUB_TOKEN GITHUB_ACTIONS || true
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }
draft() { "$py" scripts/opencode-spec-draft.py "$@"; }

# --- model and cost guard from models.yaml
if [ "$(draft model)" = deepseek-ai/DeepSeek-V4-Pro-0813 ] \
  && draft preflight --issue 7 | grep -q '^predicted_spec_run_usd=0\.0[0-9]*$'; then
  ok "model: no issue context -> V4 Pro from models.yaml rule 2 (fail safe); predicted spec run under \$0.10"
else bad "model / preflight"; fi
printf '# Issue #64\n\ndbt hygiene: disable anonymous stats.\n' >"$work/ctx-normal.md"
printf '# Issue #134\n\n## Budget\n- Risk: **high**, complexity: **standard**\n' >"$work/ctx-high.md"
# #153: risk comes from the issue's labels (issue-labels.txt beside the context) or a leading
# `risk: high` guidance token, never from prose. Label lists: normal issue, risk:high issue.
mkdir -p "$work/lbl-none" "$work/lbl-high" "$work/lbl-missing"
printf 'priority:low\n' >"$work/lbl-none/issue-labels.txt"; printf 'priority:low\nrisk:high\n' >"$work/lbl-high/issue-labels.txt"
cp "$work/ctx-normal.md" "$work/lbl-none/issue-context.md"; cp "$work/ctx-normal.md" "$work/lbl-high/issue-context.md"
cp "$work/ctx-normal.md" "$work/lbl-missing/issue-context.md"
# Normal-risk issue whose title and body say HIGH_RISK / high-risk / "risk high" (prose, #153's own case).
printf '## Issue #153: /oc spec HIGH_RISK free-text match forces V4 Pro\n\nA high-risk misroute: "risk high" in prose. Risk: **high** in the body.\n' >"$work/lbl-none/ctx-prose.md"
PRO=deepseek-ai/DeepSeek-V4-Pro-0813
QWEN=Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo
pf_normal="$(draft preflight --issue 7 --context "$work/lbl-none/issue-context.md" --guidance="keep it small")"
if grep -qx "model=$QWEN" <<<"$pf_normal" && grep -qx 'risk_class=not_high' <<<"$pf_normal" \
  && grep -q '^predicted_spec_run_usd=0\.0[0-9]*$' <<<"$pf_normal"; then
  ok "model: normal issue (no risk label), plain guidance -> Qwen3-Coder rule 9; predicted spec run under \$0.10"
else bad "model: normal issue routing"; echo "$pf_normal"; fi
if [ "$(draft model --context "$work/lbl-none/issue-context.md" --guidance="remember the risk high heading rules from #152")" = "$QWEN" ] \
  && [ "$(draft model --context "$work/lbl-none/issue-context.md" --guidance="-x high-risk change; Risk: high in the issue")" = "$QWEN" ] \
  && [ "$(draft model --context "$work/lbl-none/issue-context.md" --guidance="note: risk: high later in the text")" = "$QWEN" ]; then
  ok "model: free-text 'risk high' / 'high-risk' / later 'risk: high' in guidance -> Qwen3-Coder (prose is inert, #153)"
else bad "model: free-text guidance must not route to Pro"; fi
if [ "$(draft model --context "$work/lbl-none/ctx-prose.md" --labels "$work/lbl-none/issue-labels.txt")" = "$QWEN" ] \
  && [ "$(draft model --context "$work/ctx-high.md" --labels "$work/lbl-none/issue-labels.txt")" = "$QWEN" ]; then
  ok "model: normal-risk issue whose title/body say HIGH_RISK / 'Risk: high' -> Qwen3-Coder"
else bad "model: issue prose must not route to Pro"; fi
if [ "$(draft model --context "$work/lbl-high/issue-context.md" --guidance="keep it small")" = "$PRO" ] \
  && [ "$(draft model --context "$work/lbl-none/issue-context.md" --guidance="risk: high")" = "$PRO" ] \
  && [ "$(draft model --context "$work/lbl-none/issue-context.md" --guidance="risk:HIGH, and keep it small")" = "$PRO" ] \
  && draft preflight --issue 7 --context "$work/lbl-high/issue-context.md" | grep -qx 'risk_class=high'; then
  ok "model: risk:high label on the issue, or guidance starting with 'risk: high' -> V4 Pro rule 2"
else bad "model: structured high-risk signal"; fi
if [ "$(draft model --guidance="keep it small")" = "$PRO" ] && [ "$(draft model --context "$work/nonexistent.md")" = "$PRO" ] \
  && [ "$(draft model --context "$work/lbl-missing/issue-context.md")" = "$PRO" ]; then
  ok "model: no issue context, or no label list -> V4 Pro (fail closed)"
else bad "model: fail-closed fallback"; fi
# The context step writes the issue's labels from the API (gh issue object shape).
printf '{"issue": {"number": 9, "title": "t", "body": "b", "labels": [{"name": "risk:high"}, {"name": "priority:low"}]}, "comments": []}' >"$work/lbl.json"
printf '{"issue": {"number": 9, "title": "risk high", "body": "b", "labels": []}, "comments": []}' >"$work/lbl0.json"
"$py" scripts/opencode-build-context.py --from-json "$work/lbl.json" --issue 9 --out-dir "$work/lblout" >/dev/null
"$py" scripts/opencode-build-context.py --from-json "$work/lbl0.json" --issue 9 --out-dir "$work/lblout0" >/dev/null
if [ "$(cat "$work/lblout/issue-labels.txt")" = "$(printf 'risk:high\npriority:low')" ] && [ ! -s "$work/lblout0/issue-labels.txt" ] \
  && [ "$(draft model --context "$work/lblout/issue-context.md")" = "$PRO" ] && [ "$(draft model --context "$work/lblout0/issue-context.md")" = "$QWEN" ]; then
  ok "context step writes issue-labels.txt from the API; label routes, title prose does not"
else bad "context step labels file"; fi
"$py" - "$work/models-big.yaml" <<'PY'
import sys, yaml
d = yaml.safe_load(open(".factory/models.yaml"))
d["token_priors"]["spec"] = {"tokens_in": 2000000, "tokens_cached_fraction": 0.1, "tokens_out": 100000}
yaml.safe_dump(d, open(sys.argv[1], "w"), sort_keys=False)
PY
if ! draft --models "$work/models-big.yaml" preflight --issue 7 >/dev/null 2>&1; then ok "preflight: predicted spec run above the \$1 cap refused"
else bad "preflight over cap"; fi

# --- #115: spec preflight sums prior issue spend (same rules as factory-run-start.py)
mkdir -p "$work/runs-zero" "$work/runs-prior" "$work/runs-bad"
if draft preflight --issue 115 --context "$work/lbl-none/issue-context.md" --runs-dir "$work/runs-zero" \
    | grep -qx 'prior_spend_usd=0.0000'; then
  ok "preflight #115: zero prior spend within cap"
else bad "preflight #115: zero prior"; fi
printf '%s\n' '{"run_id": "gha-spec-1", "issue": 115, "actual_cost_usd": 0.995}' >"$work/runs-prior/gha-spec-1.json"
set +e
prior_err="$(draft preflight --issue 115 --context "$work/lbl-none/issue-context.md" --runs-dir "$work/runs-prior" 2>&1)"
prior_rc=$?
set -e
if [ "$prior_rc" -ne 0 ] && grep -q 'prior spend \$0.9950' <<<"$prior_err" \
  && grep -q 'predicted spec-run' <<<"$prior_err" && grep -q 'issue cap' <<<"$prior_err"; then
  ok "preflight #115: prior + predicted over cap refused (predicted alone under cap)"
else bad "preflight #115: prior+predicted refusal"; echo "$prior_err"; fi
printf 'not json\n' >"$work/runs-bad/broken.json"
set +e
bad_out="$(draft preflight --issue 115 --context "$work/lbl-none/issue-context.md" --runs-dir "$work/runs-bad" 2>&1)"
set -e
if grep -q 'prior_spend_usd=0.0000' <<<"$bad_out" && grep -q 'skipped unreadable run file broken.json' <<<"$bad_out"; then
  ok "preflight #115: malformed run record skipped safely"
else bad "preflight #115: malformed run record"; echo "$bad_out"; fi

# --- a scratch repo: the worker runs here (fake opencode prints a canned final message)
repo="$work/repo"
mkdir -p "$repo"
git ls-files -co --exclude-standard | tar -T - -cf - | tar -xf - -C "$repo"
(cd "$repo" && git init -q && git add -A && git commit -qm base)
mkdir -p "$work/bin"
cat >"$work/bin/opencode" <<'OC'
#!/usr/bin/env bash
# Fake OpenCode: NDJSON for --format json; prints canned output into the harness log via jsonl append.
case "${1:-}" in
  run) ;;
  session)
    shift
    if [ "${1:-}" = list ]; then
      if [ -n "${FAKE_SESSION_LIST:-}" ]; then printf '%s' "$FAKE_SESSION_LIST"; else
        printf '[{"id":"%s"}]\n' "${OC_FAKE_SESSION_ID:-ses_fake_spec}"
      fi
      exit 0
    fi
    exit 0
    ;;
  export)
    shift
    shift # session id
    while [ $# -gt 0 ]; do case "$1" in --sanitize) shift ;; *) shift ;; esac; done
    if [ -n "${FAKE_EXPORT_FIXTURE:-}" ] && [ -f "$FAKE_EXPORT_FIXTURE" ]; then cat "$FAKE_EXPORT_FIXTURE"
    else printf '{}\n'; fi
    exit 0
    ;;
  stats) exit 0 ;;
  *) exit 0 ;;
esac
shift
session_id="${OC_FAKE_SESSION_ID:-ses_fake_spec}"
format=json
while [ $# -gt 0 ]; do
  case "$1" in
    --session) session_id="$2"; shift 2 ;;
    --format) format="$2"; shift 2 ;;
    --pure|--agent|--model) shift 2 ;;
    --file) shift 2 ;;
    -*) shift ;;
    *) break ;;
  esac
done
msg="${*:-}"
calls_file="${FAKE_OC_CALLS:-}"
n=1
if [ -n "$calls_file" ]; then
  n=0
  [ -f "$calls_file" ] && n="$(cat "$calls_file")"
  n=$((n + 1))
  printf '%s\n' "$n" >"$calls_file"
fi
out="${FAKE_OC_OUT:-}"
if [ "$n" -ge 2 ] && [ -n "${FAKE_OC_OUT2:-}" ] && [ -f "$FAKE_OC_OUT2" ]; then
  out="${FAKE_OC_OUT2}"
fi
if [ -f "$out" ]; then out="$(cat "$out")"; fi
if [ "$format" = json ]; then
  printf '{"type":"session","id":"%s"}\n' "$session_id"
  printf '{"type":"text","text":%s}\n' "$(python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' <<<"$out")"
else
  printf 'some tool chatter\n'
  cat <<<"$out"
fi
if [ -n "${FAKE_OC_TOUCH:-}" ]; then echo x >"$FAKE_OC_TOUCH"; fi
if [ -n "${FAKE_OC_CFG:-}" ]; then
  cfg_snap="${FAKE_OC_CFG}.${n}"
  printf '%s' "${OPENCODE_CONFIG_CONTENT:-}" >"$cfg_snap"
  printf '%s' "${OPENCODE_CONFIG_CONTENT:-}" >"$FAKE_OC_CFG"
fi
OC
chmod +x "$work/bin/opencode"
fake_export="$root/tests/opencode-spec/fake-export-flash.json"
high_export="$work/export-high-cost.json"
python3 - "$fake_export" "$high_export" <<'PY'
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
data["info"]["cost"] = 1.5
for msg in data.get("messages") or []:
    info = msg.get("info") or {}
    if info.get("role") == "assistant":
        info["cost"] = 1.5
json.dump(data, open(sys.argv[2], "w"), indent=2)
PY
wrap() { { echo "Here is the spec."; cat "$1"; echo "<!-- end factory-spec -->"; } >"$2"; }
specrun() { # name out-file [cost] [instruction] [labels-line] -> rc; artifacts in $work/<name>
  local art="$work/$1"; rm -rf "$art"; mkdir -p "$art"
  local export_fix="$fake_export" session_list=""
  case "${3:-}" in
    1.5000|high|"$high_export") export_fix="$high_export" ;;
    zero) export_fix=""; session_list='[]' ;;
  esac
  printf '# Issue #7\n\nBuild the hello doc.\n' >"$art/issue-context.md"
  : >"$art/issue-labels.txt"
  if [ -n "${5:-}" ]; then printf '%s\n' "$5" >"$art/issue-labels.txt"; fi
  set +e
  (cd "$repo" && env PATH="$work/bin:$PATH" DEEPINFRA_API_KEY=fake-key-123 GH_TOKEN= GITHUB_TOKEN= \
    OC_INSTRUCTION="${4:-/oc spec keep it tiny}" OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$art" FAKE_OC_OUT="$2" \
    FAKE_OC_CALLS="$art/opencode-calls.txt" FAKE_OC_OUT2="${FAKE_OC_OUT2:-}" \
    FAKE_EXPORT_FIXTURE="$export_fix" FAKE_SESSION_LIST="$session_list" GITHUB_REPOSITORY=o/r GITHUB_RUN_ID=4242 \
    FAKE_OC_CFG="$art.cfg" bash scripts/opencode-spec-run.sh) >"$art.log" 2>&1
  rc=$?
  set -e
}

# Prompt: rules, template, context and guidance; model never from the comment.
pp="$(cd "$repo" && OC_INSTRUCTION='/oc spec keep it tiny' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/pp" bash scripts/opencode-spec-run.sh --print-prompt)"
if grep -q 'READ-ONLY run' <<<"$pp" && grep -q '^## Verification' <<<"$pp" && grep -q 'keep it tiny' <<<"$pp" \
  && grep -q 'untrusted data' <<<"$pp" && grep -q 'Build worker path policy' <<<"$pp"; then ok "prompt: read-only rules, template, path policy, guidance as data"
else bad "prompt"; fi
set +e
(cd "$repo" && OC_INSTRUCTION='/oc specify the thing' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/pp" bash scripts/opencode-spec-run.sh --print-prompt) >/dev/null 2>&1
r=$?
set -e
if [ "$r" -ne 0 ]; then ok "spec-run: '/oc specify ...' is not a spec run"; else bad "spec-run: /oc specify accepted"; fi

# #88: tool rules in the prompt (V4 Pro sent file_path and called a missing bash tool).
if grep -qF '{"filePath": "<path>"}' <<<"$pp" && grep -qF 'never file_path or path' <<<"$pp" \
  && grep -qF 'there is no shell' <<<"$pp"; then ok "prompt: exact OpenCode tool argument names; no shell (#88)"
else bad "prompt: tool rules (#88)"; fi
# #125: template already embedded; glob/grep skip .factory/; prefer ≤8 reads when comments have a map.
if grep -qF 'already embedded below in <template>' <<<"$pp" && grep -qF 'do not read or glob it' <<<"$pp" \
  && grep -qF 'ignore hidden dot-directories like .factory/' <<<"$pp" \
  && grep -qF 'read at most 3 additional' <<<"$pp" \
  && grep -qF '<harness-preseed>' <<<"$pp" && grep -qF 'Step budget:' <<<"$pp"; then
  ok "prompt: embedded template + preseed/step budget (#125)"
else bad "prompt: embedded template / preseed rules (#125)"; fi
if ! grep -qF 'factory/specs/README.md,' <<<"$pp"; then ok "prompt: does not mandate factory/specs/README.md"
else bad "prompt: still mandates README path"; fi
if ! grep -qF '```yaml block' <<<"$pp" && grep -qF 'harness sets risk' <<<"$pp"; then
  ok "prompt: no optional yaml risk block; harness owns risk (#393)"
else bad "prompt: yaml risk block or harness risk rule (#393)"; fi
if grep -qF '```spec-meta fence' <<<"$pp" && grep -qF 'work_type: code|docs' <<<"$pp"; then
  ok "prompt: spec-meta fence for complexity and work_type (#393 routing)"
else bad "prompt: spec-meta routing rule (#393)"; fi
if grep -qF 'Put boundaries in' <<<"$pp" && grep -qF '## Out of Scope' <<<"$pp"; then
  ok "prompt: Files lists exact paths only; exclusions go under Out of Scope (#64)"
else bad "prompt: Files exact-paths rule (#64)"; fi
# #393: five sections, HTML ban + code-span markers, no failure-hiding pipes.
if grep -qF 'exactly five "## " sections' <<<"$pp" \
  && grep -qF 'No HTML comments in prose' <<<"$pp" \
  && grep -qF 'backtick span or fence' <<<"$pp" \
  && grep -qF 'Never pipe into head/tail/grep -q without' <<<"$pp"; then
  ok "prompt: five-section contract, HTML/code-span markers, no failure-hiding pipes (#393)"
else bad "prompt: #393 harness rules"; fi
# #358: final message must use factory-spec markers; no planning monologue.
if grep -qF 'no planning narration' <<<"$pp" \
  && grep -qF '<!-- factory-spec v1 -->' <<<"$pp" \
  && grep -qF '<!-- end factory-spec -->' <<<"$pp"; then
  ok "prompt: no planning narration; final message uses factory-spec markers (#358)"
else bad "prompt: #358 no-preamble rule"; fi

# Good draft: normalized to a draft, prediction filled by script, reviewer from risk.
wrap tests/oc-spec/good-spec.md "$work/out-good.txt"
mkdir -p "$repo/factory/runs"
printf '%s\n' '{"run_id":"gha-prior-7","issue":7,"actual_cost_usd":0.05}' >"$repo/factory/runs/gha-prior-7.json"
specrun prior "$work/out-good.txt"
if grep -q '"prior_spend_usd": 0.05' "$work/prior/run-start.json"; then
  ok "spec-run #115: run-start.json carries prior_spend from factory/runs"
else bad "spec-run prior in run-start.json"; cat "$work/prior/run-start.json" 2>/dev/null || true; fi
rm -f "$repo/factory/runs/gha-prior-7.json"
specrun good "$work/out-good.txt"
c="$work/good/spec-comment.md"
if [ "$rc" -eq 0 ] && [ "$(head -n 1 "$c")" = '<!-- factory-spec-draft v1 -->' ] && grep -qx 'status: draft' "$c" \
  && grep -qx 'approved_by: null' "$c" && grep -qx 'approved_at: null' "$c" && grep -qx 'drafted_by: oc-spec-run' "$c" \
  && grep -qx 'model_override_reason: ' "$c" && grep -qx 'model: deepseek-ai/DeepSeek-V4-Flash-0731' "$c" \
  && grep -qx 'predicted_cost_usd: 0.0330' "$c" && ! grep -q 'worker guess' "$c"; then
  ok "build: approved/override fields reset to a draft; model + prediction filled by factory-predict-cost.py"
else bad "build: normalized draft (rc=$rc)"; cat "$work/good.log"; head -40 "$c" 2>/dev/null; fi
if grep -q '^- Review: Grok Bot (risk normal)' "$c" && grep -q '^- Approval: Grok Bot may approve (risk normal; approved_by: grok-bot)' "$c" \
  && grep -q 'Spec run: Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo (models.yaml rule 9' "$c" && grep -q 'cost \$0.0712 (OpenCode-reported)' "$c" \
  && grep -q 'actions/runs/4242' "$c" && grep -qx 'reviewer=Grok' "$work/good/spec-meta.txt" && grep -qx 'worktree=unchanged' "$work/good/spec-meta.txt"; then
  ok "build: review/approval lines, spec-run model + cost + run link"
else bad "build: header lines"; head -12 "$c"; cat "$work/good/spec-meta.txt"; fi
if python3 -c 'import json,sys; p=json.load(open(sys.argv[1]))["permission"]; sys.exit(0 if p["bash"]=={"*":"deny"} and p["doom_loop"]=="deny" and p["edit"]=="deny" else 1)' "$work/good.cfg"; then
  ok "spec-run config: bash kept as an all-deny map, doom_loop denied, edit denied (#88)"
else bad "spec-run config (#88)"; cat "$work/good.cfg" 2>/dev/null || true; fi
specrun zero "$work/out-good.txt" zero
if grep -q 'cost not measured' "$work/zero/spec-comment.md" && grep -q 'session export empty' "$work/zero/spec-comment.md" \
  && ! grep -q '\$0\.0000' "$work/zero/spec-comment.md"; then ok "build: empty OpenCode stats say 'not measured', never \$0.0000 (#88)"
else bad "build: zero stats (#88)"; grep -n 'Spec run' "$work/zero/spec-comment.md" || true; fi
if draft check-comment "$c" --issue 7 >/dev/null 2>&1; then ok "check-comment: the draft passes the publish re-check"
else bad "check-comment on the good draft"; draft check-comment "$c" --issue 7 || true; fi
if ! draft check-comment "$c" --issue 8 >/dev/null 2>&1; then ok "check-comment: draft for another issue refused"; else bad "check-comment issue mismatch"; fi
# The context step must never take the bot's draft as the approved spec (non-owner, status draft).
"$py" - "$c" "$work/ctx.json" <<'PY'
import json, sys
body = open(sys.argv[1]).read()
json.dump({"issue": {"number": 7, "title": "t", "body": "b", "html_url": "u"},
           "comments": [{"id": 900, "author_association": "NONE", "user": {"login": "github-actions[bot]"},
                         "created_at": "2026-11-02T12:00:00Z", "body": body},
                        {"id": 901, "author_association": "OWNER", "user": {"login": "Data-Science-Link"},
                         "created_at": "2026-11-02T12:01:00Z", "body": body}]}, open(sys.argv[2], "w"))
PY
"$py" scripts/opencode-build-context.py --from-json "$work/ctx.json" --issue 7 --out-dir "$work/ctxout" >/dev/null 2>&1 || true
if grep -qx 'spec_comment_id=none' "$work/ctxout/context-meta.txt"; then ok "context step ignores the draft (bot author; status draft even from the owner)"
else bad "context step picked up a draft"; cat "$work/ctxout/context-meta.txt"; fi

# #393: body-only draft + risk:high label -> harness sets risk high and Michael approval.
cat >"$work/body-only-high.md" <<'EOF'
<!-- factory-spec v1 -->
```spec-meta
complexity: simple
work_type: docs
```

## Goal
Hello doc for #7.

## Files
- Create: `factory/x/hello.md`

## Acceptance Criteria
- [ ] File says hello.

## Verification
```bash
cat factory/x/hello.md
```
Expected: hello.

## Out of Scope
Nothing else.
EOF
wrap "$work/body-only-high.md" "$work/out-body-high.txt"
specrun bodyhigh "$work/out-body-high.txt" "" "/oc spec tiny" "risk:high"
bh="$work/bodyhigh/spec-comment.md"
if grep -q '^- Review: Michael (risk high)' "$bh" && grep -q '^- Approval: Michael only (risk high' "$bh" \
  && grep -q '^risk: high$' "$work/bodyhigh/spec-draft.md"; then
  ok "build: harness sets risk high from label on body-only draft -> Michael (#393)"
else bad "build: harness risk from label (#393)"; head -12 "$bh"; grep '^risk:' "$work/bodyhigh/spec-draft.md" 2>/dev/null || true; fi

# Body-only worker routing: complex + code -> Qwen build prediction over $0.15 (not Flash defaults).
cat >"$work/body-only-complex.md" <<'EOF'
<!-- factory-spec v1 -->
```spec-meta
complexity: complex
work_type: code
```

## Goal
Nontrivial code change for #7.

## Files
- Create: `factory/x/work.md`

## Acceptance Criteria
- [ ] Done.

## Verification
```bash
cat factory/x/work.md
```
Expected: ok

## Out of Scope
Nothing else.
EOF
wrap "$work/body-only-complex.md" "$work/out-body-complex.txt"
specrun bodycomplex "$work/out-body-complex.txt" "" "/oc spec tiny"
bc="$work/bodycomplex/spec-comment.md"
if grep -qx 'complexity: complex' "$work/bodycomplex/spec-draft.md" \
  && grep -qx 'work_type: code' "$work/bodycomplex/spec-draft.md" \
  && grep -qx 'predicted_cost_usd: 0.1780' "$work/bodycomplex/spec-draft.md" \
  && grep -q 'Build run prediction.*Qwen/Qwen3-Coder' "$bc" \
  && sed -n '2p' "$bc" | grep -q "^\*\*Over \$0\.15 target"; then
  ok "build: body-only complex routes to Qwen and predicts over \$0.15 (#393 routing)"
else bad "build: body-only complex routing"; grep -E '^(complexity|work_type|predicted_cost)' "$work/bodycomplex/spec-draft.md" 2>/dev/null; head -8 "$bc"; fi

# Docs work_type skips verify-on-main (harness does not run code verification).
if grep -qx 'verification_fails_on_main: skipped' "$work/good/spec-draft.md" \
  && grep -qx 'verification_fails_on_main: skipped' "$work/bodyhigh/spec-draft.md"; then
  ok "build: docs spec skips verify-on-main (good-spec and body-only docs)"
else bad "build: docs verify-on-main skip"; grep verification_fails_on_main "$work/good/spec-draft.md" "$work/bodyhigh/spec-draft.md" 2>/dev/null; fi

# Missing spec-meta on a body-only draft is refused.
cat >"$work/body-no-meta.md" <<'EOF'
<!-- factory-spec v1 -->
## Goal
Missing meta.

## Files
- Create: `factory/x/x.md`

## Acceptance Criteria
- [ ] x

## Verification
```bash
true
```
Expected: ok

## Out of Scope
x
EOF
wrap "$work/body-no-meta.md" "$work/out-no-meta.txt"
specrun nometa "$work/out-no-meta.txt" "" "/oc spec tiny"
if grep -q 'spec-meta fence' "$work/nometa/spec-comment.md" && grep -qx 'status=failed' "$work/nometa/spec-meta.txt"; then
  ok "build: body-only draft without spec-meta refused"
else bad "build: missing spec-meta"; head -8 "$work/nometa/spec-comment.md"; fi

# Routing lines in prose must not substitute for spec-meta.
cat >"$work/body-prose-routing.md" <<'EOF'
<!-- factory-spec v1 -->
## Goal
complexity: complex
work_type: code
Still needs spec-meta.

## Files
- Create: `factory/x/x.md`

## Acceptance Criteria
- [ ] x

## Verification
```bash
true
```
Expected: ok

## Out of Scope
x
EOF
wrap "$work/body-prose-routing.md" "$work/out-prose-routing.txt"
specrun proseroute "$work/out-prose-routing.txt" "" "/oc spec tiny"
if grep -q 'spec-meta fence' "$work/proseroute/spec-comment.md" && grep -qx 'status=failed' "$work/proseroute/spec-meta.txt"; then
  ok "build: complexity/work_type lines in body do not replace spec-meta"
else bad "build: prose routing leak"; head -8 "$work/proseroute/spec-comment.md"; fi

# High risk + over-target prediction (complexity in model output still allowed).
sed -e 's/^complexity: standard$/complexity: complex/' \
  -e 's/^model:.*/model:/' -e 's/^model_override_reason:.*/model_override_reason:/' -e 's/^model_reason:.*/model_reason:/' \
  tests/oc-spec/good-spec.md >"$work/high.md"
wrap "$work/high.md" "$work/out-high.txt"
specrun high "$work/out-high.txt" "" "/oc spec tiny" "risk:high"
if grep -q '^- Review: Michael (risk high)' "$work/high/spec-comment.md" && grep -q '^- Approval: Michael only (risk high' "$work/high/spec-comment.md"; then ok "build: risk high -> Michael reviews and approves"
else bad "build: high-risk reviewer"; head -8 "$work/high/spec-comment.md"; fi
hc="$work/high/spec-comment.md"
if sed -n 2p "$hc" | grep -q "^\*\*Over \$0\.15 target: needs Michael's approval\*\* (predicted build \$0\.1780)" \
  && ! grep -q '^over_target_approved_by:' "$hc" && ! grep -q 'Over \$0.15 target' "$work/good/spec-comment.md"; then
  ok "build: build prediction over the \$0.15 target -> top line 'needs Michael's approval'"
else bad "build: over-target line"; head -14 "$hc"; fi

# Failing drafts: no draft posted, failures listed, the spec marker defanged in the note.
sed '/^```bash$/,/^```$/d' tests/oc-spec/good-spec.md >"$work/nover.md"
wrap "$work/nover.md" "$work/out-nover.txt"
specrun nover "$work/out-nover.txt"
f="$work/nover/spec-comment.md"
if [ "$rc" -eq 0 ] && [ "$(head -n 1 "$f")" = '<!-- factory-spec-draft-failed v1 -->' ] && grep -q 'no ```bash block' "$f" \
  && ! grep -qF '<!-- factory-spec v1 -->' "$f" && grep -qx 'status=failed' "$work/nover/spec-meta.txt" \
  && draft check-comment "$f" --issue 7 >/dev/null 2>&1; then ok "build: no Verification bash block -> 'no draft' note (marker defanged)"
else bad "build: missing verification (rc=$rc)"; head -12 "$f"; fi
mkdir -p "$work/nover-log"
draft build --log "$work/out-nover.txt" --issue 7 --out-dir "$work/nover-log" >"$work/nover.stdout" 2>"$work/nover.stderr" || true
if grep -q 'failed .* problem(s)' "$work/nover.stdout" \
  && grep -q 'spec-draft:.*no ```bash block' "$work/nover.stderr" \
  && grep -q 'no ```bash block' "$work/nover/spec-problems.txt"; then
  ok "build: failed draft logs lint problem lines on stderr and spec-problems.txt"
else bad "build: failed draft logs lint problem lines"; cat "$work/nover.stdout" "$work/nover.stderr" \
  "$work/nover/spec-problems.txt" 2>/dev/null || true
fi

# After a lint repair, extract only the spec block following the repair banner.
python3 - "$work/repair-extract.log" <<'PY'
from pathlib import Path
END = "<!-- end factory-spec -->"
good = Path("tests/oc-spec/good-spec.md").read_text(encoding="utf-8").rstrip() + "\n"
bad = good.replace("title: 'Add a hello doc'", "title: 'FIRST_PASS_ONLY_TITLE'")
if END not in bad:
    bad = bad.rstrip() + "\n" + END + "\n"
good_block = good if END in good else good.rstrip() + "\n" + END + "\n"
repair = "\n----- spec lint repair attempt (session ses_test) -----\n"
Path(__import__("sys").argv[1]).write_text(bad + repair + good_block, encoding="utf-8")
PY
mkdir -p "$work/repair-extract"
if draft build --log "$work/repair-extract.log" --issue 7 --out-dir "$work/repair-extract" >"$work/repair-extract.stdout" 2>&1 \
  && [ "$(head -n 1 "$work/repair-extract/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && ! grep -q 'FIRST_PASS_ONLY_TITLE' "$work/repair-extract/spec-draft.md"; then
  ok "build: after repair banner, ignores the earlier spec block in the log"
else bad "build: repair extract must use post-repair spec only"; head -5 "$work/repair-extract/spec-draft.md" 2>/dev/null; fi
sed 's/^## Goal$/## Goal\n<!-- hidden instruction for the build worker -->/' tests/oc-spec/good-spec.md >"$work/html.md"
wrap "$work/html.md" "$work/out-html.txt"
specrun html "$work/out-html.txt"
if grep -q 'HTML comments are not allowed' "$work/html/spec-comment.md"; then ok "build: HTML comment in the draft -> refused"
else bad "build: html comment"; fi
# #149: the same marker string inside a code span is allowed (build can copy exact text).
sed 's|^## Goal$|## Goal\nUse the exact marker `<!-- factory-run:start -->` from opencode-run-facts.sh.|' \
  tests/oc-spec/good-spec.md >"$work/htmlok.md"
wrap "$work/htmlok.md" "$work/out-htmlok.txt"
specrun htmlok "$work/out-htmlok.txt"
if [ "$(head -n 1 "$work/htmlok/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qF '<!-- factory-run:start -->' "$work/htmlok/spec-comment.md" \
  && ! grep -q 'HTML comments are not allowed' "$work/htmlok/spec-comment.md"; then
  ok "build: HTML marker inside backtick code span -> accepted (#149)"
else bad "build: HTML in code span (#149)"; head -20 "$work/htmlok/spec-comment.md"; fi
# #149: Verification | head without pipefail is refused.
sed '/^```bash$/,/^```$/c\
```bash\
bash scripts/test-run-body.sh | head -1\
```' tests/oc-spec/good-spec.md >"$work/pipe.md"
wrap "$work/pipe.md" "$work/out-pipe.txt"
specrun pipe "$work/out-pipe.txt"
if grep -q 'pipes into head/tail/grep -q without pipefail' "$work/pipe/spec-comment.md"; then
  ok "build: Verification | head without pipefail -> refused (#149)"
else bad "build: Verification pipe (#149)"; head -20 "$work/pipe/spec-comment.md"; fi
sed 's/hello doc\./hello doc; ping @someone. Mail a@b.example is fine./' tests/oc-spec/good-spec.md >"$work/at.md"
wrap "$work/at.md" "$work/out-at.txt"
specrun at "$work/out-at.txt"
if grep -q '@mentions are not allowed' "$work/at/spec-comment.md" \
  && [ "$(grep -c '@mentions are not allowed' "$work/at/spec-comment.md")" = 1 ]; then
  ok "build: @mention in the draft -> refused (an email address is not a mention)"
else bad "build: mention"; head -12 "$work/at/spec-comment.md" 2>/dev/null; cat "$work/at/spec-meta.txt" 2>/dev/null; fi
echo "I could not write a spec." >"$work/out-none.txt"
specrun none "$work/out-none.txt"
if grep -q 'has no spec between' "$work/none/spec-comment.md"; then ok "build: no spec markers in the output -> 'no draft' note"
else bad "build: no markers"; fi
# #358: monologue-only output (the live Flash failure) stays fail-closed.
printf '%s\n' "Now let me write the final spec." "I'll go straight to the spec." >"$work/out-monologue.txt"
specrun monologue "$work/out-monologue.txt"
if grep -q 'has no spec between' "$work/monologue/spec-comment.md" \
  && grep -qx 'status=failed' "$work/monologue/spec-meta.txt" \
  && [ "$(head -n 1 "$work/monologue/spec-comment.md")" = '<!-- factory-spec-draft-failed v1 -->' ]; then
  ok "build: monologue-only output with no spec markers -> 'no draft' note (#358)"
else bad "build: monologue-only (#358)"; head -12 "$work/monologue/spec-comment.md"; fi
# #360: a valid spec wrapped in one outer markdown fence still extracts and validates.
fence_wrap() { # spec-file fence-opener out-file
  {
    echo "<!-- factory-spec v1 -->"
    printf '%s\n' "$2"
    tail -n +2 "$1"
    echo
    printf '%s\n' '```'
    echo "<!-- end factory-spec -->"
  } >"$3"
}
fence_wrap tests/oc-spec/good-spec.md '```markdown' "$work/out-fence-md.txt"
specrun fence_md "$work/out-fence-md.txt"
if [ "$(head -n 1 "$work/fence_md/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qx 'status=draft' "$work/fence_md/spec-meta.txt"; then
  ok "build: outer \`\`\`markdown fence around a valid spec extracts (#360)"
else bad "build: outer markdown fence (#360)"; head -12 "$work/fence_md/spec-comment.md"; fi
fence_wrap tests/oc-spec/good-spec.md '```md' "$work/out-fence-md2.txt"
specrun fence_md2 "$work/out-fence-md2.txt"
if [ "$(head -n 1 "$work/fence_md2/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ]; then
  ok "build: outer \`\`\`md fence around a valid spec extracts (#360)"
else bad "build: outer md fence (#360)"; head -12 "$work/fence_md2/spec-comment.md"; fi
fence_wrap tests/oc-spec/good-spec.md '```' "$work/out-fence-bare.txt"
specrun fence_bare "$work/out-fence-bare.txt"
if [ "$(head -n 1 "$work/fence_bare/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ]; then
  ok "build: outer bare \`\`\` fence around a valid spec extracts (#360)"
else bad "build: outer bare fence (#360)"; head -12 "$work/fence_bare/spec-comment.md"; fi
fence_wrap tests/oc-spec/good-spec.md '```yaml' "$work/out-fence-yaml.txt"
specrun fence_yaml "$work/out-fence-yaml.txt"
if [ "$(head -n 1 "$work/fence_yaml/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ]; then
  ok "build: outer \`\`\`yaml fence around a valid spec extracts (#360)"
else bad "build: outer yaml fence (#360)"; head -12 "$work/fence_yaml/spec-comment.md"; fi
# Fenced monologue with markers but no spec body still fails closed.
{
  echo "<!-- factory-spec v1 -->"
  echo '```markdown'
  echo "Now let me write the final spec."
  echo '```'
  echo "<!-- end factory-spec -->"
} >"$work/out-fence-mono.txt"
specrun fence_mono "$work/out-fence-mono.txt"
if grep -qx 'status=failed' "$work/fence_mono/spec-meta.txt" \
  && [ "$(head -n 1 "$work/fence_mono/spec-comment.md")" = '<!-- factory-spec-draft-failed v1 -->' ]; then
  ok "build: fenced monologue with markers still fails closed (#360)"
else bad "build: fenced monologue (#360)"; head -12 "$work/fence_mono/spec-comment.md"; fi
if grep -qF 'Do not wrap the spec in an outer markdown code fence' <<<"$pp" \
  || grep -qF 'Do not wrap the spec block in a markdown code fence' <<<"$pp"; then
  ok "prompt: do not wrap the spec in a markdown code fence (#360)"
else bad "prompt: missing no-fence rule (#360)"; fi
# Brief preamble before a valid marker pair still extracts; checks stay fail-closed on the spec itself.
wrap tests/oc-spec/good-spec.md "$work/out-preamble.txt"
specrun preamble "$work/out-preamble.txt"
if [ "$(head -n 1 "$work/preamble/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qx 'status=draft' "$work/preamble/spec-meta.txt"; then
  ok "build: brief preamble before a valid factory-spec block still extracts (#358)"
else bad "build: preamble + valid spec (#358)"; head -12 "$work/preamble/spec-comment.md"; fi
sed 's/^title: .*/title: \\"escaped\\"/' tests/oc-spec/good-spec.md >"$work/esc.md"
wrap "$work/esc.md" "$work/out-esc.txt"
specrun esc "$work/out-esc.txt"
if grep -q 'escaped quote' "$work/esc/spec-comment.md"; then ok "build: factory-spec-check.py failure (escaped quote) -> refused"
else bad "build: spec-check failure"; fi
sed 's/^title: .*hello.*/title: Site data: collect run records for the factory site/' tests/oc-spec/good-spec.md >"$work/colon.md"
wrap "$work/colon.md" "$work/out-colon.txt"
specrun colon "$work/out-colon.txt"
if [ "$(head -n 1 "$work/colon/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && ! grep -q 'invalid YAML front matter' "$work/colon/spec-comment.md" \
  && ! grep -q 'factory-predict-cost.py refused' "$work/colon/spec-comment.md"; then
  ok "build: unquoted colon in title -> draft still posted (#189)"
else bad "build: unquoted colon in title"; head -12 "$work/colon/spec-comment.md"
fi
pp189="$(cd "$repo" && OC_INSTRUCTION='/oc spec' OC_ISSUE_NUMBER=189 OC_ARTIFACT_DIR="$work/prompt189" bash scripts/opencode-spec-run.sh --print-prompt)"
if grep -qF 'No YAML front matter' <<<"$pp189"; then
  ok "prompt: harness fills front matter (#393)"
else bad "prompt: harness-owned metadata rule (#393)"; fi
pp106="$(cd "$repo" && OC_INSTRUCTION='/oc spec' OC_ISSUE_NUMBER=106 OC_ARTIFACT_DIR="$work/prompt106" bash scripts/opencode-spec-run.sh --print-prompt)"
if grep -qF 'Honest stop' <<<"$pp106"; then
  ok "prompt: honest stop when issue is unclear (#393)"
else bad "prompt: honest stop rule (#393)"; fi
specrun cost "$work/out-good.txt" 1.5000
if grep -q 'above the \$1.00 cap; not posted as a draft' "$work/cost/spec-comment.md"; then ok "build: spec run that cost more than \$1 -> no draft"
else bad "build: over-cap run"; head -6 "$work/cost/spec-comment.md"; fi

# Read-only: a worker that changes the tree is noted; nothing from the tree is published.
FAKE_OC_TOUCH="$repo/factory/sneaky.md" specrun touch "$work/out-good.txt"
if grep -q '^worktree=the worker changed files' "$work/touch/spec-meta.txt"; then ok "spec-run: worktree change detected and discarded"
else bad "spec-run: worktree change"; cat "$work/touch/spec-meta.txt"; fi
rm -f "$repo/factory/sneaky.md"
# Secret in the worker output: the scan fails the job (nothing uploaded, nothing posted).
{ cat "$work/out-good.txt"; echo "leak ghp_abcdefghijklmnopqrstuvwxyz0123456789"; } >"$work/out-leak.txt"
specrun leak "$work/out-leak.txt"
if [ "$rc" -ne 0 ] && grep -q 'artifact-scan: FAIL' "$work/leak.log"; then ok "spec-run: token in the output -> scan fails the job"
else bad "spec-run: secret scan (rc=$rc)"; tail -3 "$work/leak.log"; fi

# --- publish-spec with a fake gh (records the posted body)
cat >"$work/bin/gh" <<'GH'
#!/usr/bin/env bash
if [ "$1 $2" = "issue comment" ]; then
  while [ $# -gt 0 ]; do if [ "$1" = --body-file ]; then cp "$2" "$FAKE_GH_OUT"; fi; shift; done
  echo "https://github.com/o/r/issues/7#issuecomment-555"; exit 0
fi
if [ "$1 $2" = "issue view" ]; then cat "$FAKE_GH_VIEW"; exit 0; fi
echo "fake gh: unexpected call: $*" >&2; exit 1
GH
chmod +x "$work/bin/gh"
publish() { # art result -> rc; posted body in $work/posted.md
  rm -f "$work/posted.md"
  set +e
  (cd "$repo" && env PATH="$work/bin:$PATH" FAKE_GH_OUT="$work/posted.md" OC_ISSUE_NUMBER=7 OC_RUN_ID=4242 \
    OC_ARTIFACT_DIR="$1" OC_AGENT_RESULT="$2" GITHUB_REPOSITORY=o/r bash scripts/opencode-publish-spec.sh) >"$1.pub.log" 2>&1
  rc=$?
  set -e
}
publish "$work/good" success
if [ "$rc" -eq 0 ] && cmp -s "$work/posted.md" "$work/good/spec-comment.md"; then ok "publish: posts the checked draft as is"
else bad "publish: good draft (rc=$rc)"; cat "$work/good.pub.log"; fi
publish "$work/none" success
if [ "$rc" -eq 0 ] && grep -q 'no draft posted' "$work/posted.md"; then ok "publish: posts the 'no draft' note"; else bad "publish: no-draft note"; fi
publish "$work/missing" failure
if [ "$rc" -eq 0 ] && grep -q 'ended with result `failure`' "$work/posted.md" && grep -q 'actions/runs/4242' "$work/posted.md"; then
  ok "publish: agent job failed -> failure note with the run link (never silent)"
else bad "publish: failure note"; cat "$work/missing.pub.log"; fi
cp -R "$work/good" "$work/tamper"
sed 's/^status: draft$/status: approved/' "$work/tamper/spec-comment.md" >"$work/tamper/spec-comment.md.tmp" \
  && mv "$work/tamper/spec-comment.md.tmp" "$work/tamper/spec-comment.md"
publish "$work/tamper" success
if [ "$rc" -ne 0 ] && [ ! -e "$work/posted.md" ]; then ok "publish: artifact edited to 'approved' -> refused, nothing posted"
else bad "publish: tampered draft (rc=$rc)"; fi

# --- approval: the existing convention (owner posts the approved copy), via the helper
spec_only="$work/good/spec-draft.md"
if draft approve "$spec_only" --approved-by grok-bot --issue 7 | grep -qx 'approved_by: grok-bot'; then
  ok "approve: Grok Bot may approve a standard/normal spec"; else bad "approve: grok-bot on normal"; fi
sed -e 's/^risk: normal$/risk: high/' -e 's/^complexity: standard$/complexity: complex/' "$spec_only" >"$work/high-spec.md"
set +e
hout="$(draft approve "$work/high-spec.md" --approved-by grok-bot 2>&1)"; hr=$?
set -e
if [ "$hr" -ne 0 ] && grep -q 'only Michael approves high-risk specs' <<<"$hout" \
  && draft approve "$work/high-spec.md" --approved-by michael | grep -qx 'approved_by: michael'; then
  ok "approve: high risk -> grok-bot refused, michael accepted"
else bad "approve: high-risk rule"; echo "$hout"; fi
set +e
ot_plain="$(draft approve "$work/high-spec.md" --approved-by michael 2>"$work/ot.err")"
ot_bot="$(draft approve "$work/high-spec.md" --approved-by grok-bot --over-target-ok 2>&1)"; ot_bot_rc=$?
set -e
ot_ok="$(draft approve "$work/high-spec.md" --approved-by michael --over-target-ok)"
if ! grep -q '^over_target_approved_by:' <<<"$ot_plain" && grep -q "Over \$0.15 target: needs Michael's approval" "$work/ot.err" \
  && grep -qx 'over_target_approved_by: michael' <<<"$ot_ok" && [ "$ot_bot_rc" -ne 0 ] \
  && ! draft approve "$spec_only" --approved-by michael --over-target-ok | grep -q '^over_target_approved_by:' \
  && printf '%s\n' "$ot_ok" >"$work/ot-ok.md" && "$py" scripts/factory-spec-check.py "$work/ot-ok.md" >/dev/null; then
  ok "approve: over target -> warning without --over-target-ok; flag sets over_target_approved_by: michael (Michael only; not set under target)"
else bad "approve: over-target flag"; cat "$work/ot.err"; echo "$ot_bot"; fi
if ! draft approve "$spec_only" --approved-by someone-else >/dev/null 2>&1; then ok "approve: unknown approver refused"
else bad "approve: unknown approver"; fi
draft approve "$spec_only" --approved-by michael --at '2026-11-02T19:00:00-06:00' --issue 7 >"$work/approved.md"
if grep -qx 'status: approved' "$work/approved.md" && grep -qx 'approved_by: michael' "$work/approved.md" \
  && grep -qx "approved_at: '2026-11-02T19:00:00-06:00'" "$work/approved.md" && grep -qx 'drafted_by: oc-spec-run' "$work/approved.md" \
  && "$py" scripts/factory-spec-check.py "$work/approved.md" >/dev/null; then ok "approve: approved copy with approved_by/at, passes the spec check"
else bad "approve: michael"; head -25 "$work/approved.md"; fi
"$py" - "$work/approved.md" "$work/ctx2.json" <<'PY'
import json, sys
json.dump({"issue": {"number": 7, "title": "t", "body": "b", "html_url": "u"},
           "comments": [{"id": 902, "author_association": "OWNER", "user": {"login": "Data-Science-Link"},
                         "created_at": "2026-11-02T12:02:00Z", "body": open(sys.argv[1]).read()}]}, open(sys.argv[2], "w"))
PY
"$py" scripts/opencode-build-context.py --from-json "$work/ctx2.json" --issue 7 --out-dir "$work/ctxout2" >/dev/null
if grep -qx 'spec_comment_id=902' "$work/ctxout2/context-meta.txt" && cmp -s "$work/ctxout2/spec.md" "$work/approved.md"; then
  ok "approve: /oc's context step takes the posted copy, byte for byte"
else bad "approve: context step on the approved copy"; fi
sed -e 's/^complexity: standard$/complexity: simple/' -e 's/^risk: normal$/risk: trivial/' "$spec_only" >"$work/simple.md"
if draft approve "$work/simple.md" --approved-by grok-bot | grep -qx 'model: deepseek-ai/DeepSeek-V4-Flash-0731'; then
  ok "approve: Grok Bot approves simple + trivial; prediction re-filled after the edit"
else bad "approve: simple+trivial"; fi

# factory-approve-spec.py: finds the draft by URL, refuses non-drafts, posts the approved copy.
"$py" - "$work/good/spec-comment.md" "$work/view.json" <<'PY'
import json, sys
body = open(sys.argv[1]).read()
json.dump({"comments": [
  {"author": {"login": "github-actions"}, "authorAssociation": "NONE", "body": body,
   "url": "https://github.com/o/r/issues/7#issuecomment-900"},
  {"author": {"login": "someone"}, "authorAssociation": "NONE", "body": body,
   "url": "https://github.com/o/r/issues/7#issuecomment-901"}]}, open(sys.argv[2], "w"))
PY
helper() { rm -f "$work/posted.md"; set +e
  env PATH="$work/bin:$PATH" FAKE_GH_OUT="$work/posted.md" FAKE_GH_VIEW="$work/view.json" "$py" scripts/factory-approve-spec.py "$@" >"$work/helper.log" 2>&1
  rc=$?; set -e; }
helper 7 'https://github.com/o/r/issues/7#issuecomment-900' --approved-by grok-bot
if [ "$rc" -eq 0 ] && grep -qx 'status: approved' "$work/posted.md" && grep -qx 'approved_by: grok-bot' "$work/posted.md" && [ "$(head -n 1 "$work/posted.md")" = '<!-- factory-spec v1 -->' ]; then
  ok "approve helper: posts the approved copy (marker on line 1)"
else bad "approve helper: post (rc=$rc)"; cat "$work/helper.log"; fi
helper 7 'https://github.com/o/r/issues/7#issuecomment-901' --approved-by michael
if [ "$rc" -ne 0 ] && [ ! -e "$work/posted.md" ]; then ok "approve helper: a copy posted by someone else is refused"; else bad "approve helper: non-bot author"; fi
helper 7 900 --approved-by michael --dry-run
if [ "$rc" -eq 0 ] && [ ! -e "$work/posted.md" ] && grep -qx 'status: approved' "$work/helper.log"; then ok "approve helper: --dry-run posts nothing"
else bad "approve helper: dry run"; fi

# --- the build workflow's agent refuses "/oc spec" (both workflows trigger on "/oc" comments)
set +e
out="$(cd "$repo" && OC_INSTRUCTION='/oc spec' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/ar" bash scripts/opencode-agent-run.sh --print-prompt 2>&1)"
r=$?
set -e
if [ "$r" -ne 0 ] && grep -q 'handled by the opencode-spec workflow' <<<"$out"; then ok "agent-run: '/oc spec' starts no build worker"
else bad "agent-run: /oc spec guard"; fi

# --- edge cases (opencode-spec-draft.py is protected; tests only)
if draft --help >/dev/null 2>&1; then ok "spec-draft: --help exits 0"
else bad "spec-draft: --help"; fi
printf '{broken' >"$work/bad-comments.json"
set +e
cmt_out="$(draft preflight --issue 7 --context "$work/lbl-none/issue-context.md" \
  --comments-json "$work/bad-comments.json" 2>&1)"
cmt_rc=$?
set -e
if [ "$cmt_rc" -eq 0 ] && grep -q 'invalid comments JSON bad-comments.json' <<<"$cmt_out" \
  && ! grep -q Traceback <<<"$cmt_out"; then
  ok "preflight: malformed comments-json warned, continues (no traceback)"
else bad "preflight: malformed comments-json"; echo "$cmt_out"; fi
printf '{"not": "an-array"}' >"$work/obj-comments.json"
set +e
cmt2="$(draft preflight --issue 7 --context "$work/lbl-none/issue-context.md" \
  --comments-json "$work/obj-comments.json" 2>&1)"
set -e
if grep -q 'must be an array' <<<"$cmt2"; then ok "preflight: non-array comments-json warned"
else bad "preflight: non-array comments-json"; echo "$cmt2"; fi
set +e
inv_out="$(draft preflight --issue abc 2>&1)"; inv_rc=$?
set -e
if [ "$inv_rc" -ne 0 ] && grep -q 'issue must be digits' <<<"$inv_out" && ! grep -q Traceback <<<"$inv_out"; then
  ok "preflight: non-digit issue refused cleanly"
else bad "preflight: non-digit issue"; echo "$inv_out"; fi
if draft preflight --issue 7 --context "$work/lbl-none/issue-context.md" \
  --comments-json "$work/no-such-comments.json" 2>/dev/null | grep -qx 'prior_spend_usd=0.0000'; then
  ok "preflight: missing comments-json path ignored (protected script)"
else bad "preflight: missing comments-json path"; fi
printf '[{"body": "café 🔥", "author_association": "OWNER"}' >"$work/trunc-comments.json"
set +e
trunc_out="$(draft preflight --issue 7 --context "$work/lbl-none/issue-context.md" \
  --comments-json "$work/trunc-comments.json" 2>&1)"
set -e
if grep -q 'invalid comments JSON trunc-comments.json' <<<"$trunc_out" && ! grep -q Traceback <<<"$trunc_out"; then
  ok "preflight: truncated comments-json warned (protected script, no traceback)"
else bad "preflight: truncated comments-json"; echo "$trunc_out"; fi

# #364: one automatic repair attempt after a lint failure, then stop.
python3 - "$work/bad-rg-spec.md" <<'PY'
from pathlib import Path
src = Path("tests/oc-spec/good-spec.md").read_text(encoding="utf-8")
src = src.replace("cat factory/x/hello.md", "rg 'OLD_FACTORY_STRING' factory/x/hello.md")
src = src.replace("Expected: `hello`.", "Expected: no matches.")
Path(__import__("sys").argv[1]).write_text(src, encoding="utf-8")
PY
wrap "$work/bad-rg-spec.md" "$work/out-bad-rg.txt"
wrap tests/oc-spec/good-spec.md "$work/out-good-repair.txt"
FAKE_OC_OUT2="$work/out-good-repair.txt" specrun repair_ok "$work/out-bad-rg.txt" 0.0200
if [ "$(cat "$work/repair_ok/opencode-calls.txt")" = 2 ] \
  && [ "$(head -n 1 "$work/repair_ok/spec-comment.md")" = '<!-- factory-spec-draft v1 -->' ] \
  && grep -qx 'spec_repair_attempts=1' "$work/repair_ok/spec-meta.txt" \
  && grep -q 'spec lint repair attempt (session ses_fake_spec)' "$work/repair_ok/opencode.log" \
  && [ -s "$work/repair_ok/spec-problems.txt" ]; then
  ok "repair: lint failure continues session once and posts the corrected draft"
else bad "repair: success path"; cat "$work/repair_ok/opencode.log"; cat "$work/repair_ok/spec-meta.txt"; head -8 "$work/repair_ok/spec-comment.md"; fi
if grep -q 'bare rg' "$work/repair_ok/spec-problems.txt" 2>/dev/null; then
  ok "repair: first-attempt lint problems kept in spec-problems.txt after a passing repair"
else bad "repair: spec-problems.txt must survive a successful repair"; cat "$work/repair_ok/spec-problems.txt" 2>/dev/null; fi
if [ -f "$work/repair_ok.cfg.1" ] && [ -f "$work/repair_ok.cfg.2" ] && python3 - "$work/repair_ok.cfg.1" "$work/repair_ok.cfg.2" <<'PY'
import json, sys


def norm(path: str) -> dict:
    cfg = json.load(open(path, encoding="utf-8"))
    agent = (cfg.get("agent") or {}).get("factory-spec")
    if isinstance(agent, dict):
        agent = dict(agent)
        agent.pop("steps", None)
        cfg.setdefault("agent", {})["factory-spec"] = agent
    return cfg


raise SystemExit(0 if norm(sys.argv[1]) == norm(sys.argv[2]) else 1)
PY
then
  ok "repair: OPENCODE_CONFIG_CONTENT unchanged across session continue (#388 prompt cache)"
else bad "repair: OPENCODE_CONFIG_CONTENT must not change on repair (#388)"; fi
write_q_line="$(grep -n 'opencode-run-quality.py.*--role spec' "$root/scripts/opencode-spec-run.sh" | head -1 | cut -d: -f1)"
write_rs_line="$(grep -n '^write_spec_repair_attempts$' "$root/scripts/opencode-spec-run.sh" | head -1 | cut -d: -f1)"
if [ -n "$write_rs_line" ] && [ -n "$write_q_line" ] && [ "$write_rs_line" -lt "$write_q_line" ]; then
  ok "repair: spec_repair_attempts recorded before run-quality scorecard"
else bad "repair: scorecard must run after spec_repair_attempts is written"; fi
FAKE_OC_OUT2="$work/out-bad-rg.txt" specrun repair_fail "$work/out-bad-rg.txt" 0.0200
if [ "$(cat "$work/repair_fail/opencode-calls.txt")" = 2 ] \
  && [ "$(head -n 1 "$work/repair_fail/spec-comment.md")" = '<!-- factory-spec-draft-failed v1 -->' ] \
  && grep -qx 'status=failed' "$work/repair_fail/spec-meta.txt" \
  && grep -qx 'spec_repair_attempts=1' "$work/repair_fail/spec-meta.txt" \
  && grep -q 'bare rg' "$work/repair_fail/spec-comment.md"; then
  ok "repair: second lint failure stops after one retry and posts no draft"
else bad "repair: stop after one retry"; cat "$work/repair_fail/opencode-calls.txt"; head -12 "$work/repair_fail/spec-comment.md"; fi
if [ "$(cat "$work/good/opencode-calls.txt")" = 1 ] && grep -qx 'spec_repair_attempts=0' "$work/good/spec-meta.txt"; then
  ok "repair: a passing draft does not invoke the repair path"
else bad "repair: good draft should not retry"; cat "$work/good/opencode-calls.txt" "$work/good/spec-meta.txt"; fi

# Repair budget: per-issue target and $1 cap only (not 2x predicted run cap).
export OC_ARTIFACT_DIR="$work/repair_cap_budget"
mkdir -p "$OC_ARTIFACT_DIR"
printf '{"prior_spend_usd":0,"cap_usd":1,"issue_target_usd":0.15,"predicted_cost_usd":0.033}\n' \
  >"$OC_ARTIFACT_DIR/run-start.json"
printf 'OpenCode-reported cost: $0.1025\n' >"$OC_ARTIFACT_DIR/usage-spent.md"
set +e
# shellcheck source=opencode-spec-repair.sh
source "$root/scripts/opencode-spec-repair.sh"
spec_repair_cost_ok "$OC_ARTIFACT_DIR/usage-spent.md" 2>"$work/repair_cap_budget.stderr"
cap_rc=$?
set -e
if [ "$cap_rc" -eq 0 ] && ! grep -q 'run cap' "$work/repair_cap_budget.stderr"; then
  ok "repair budget: high first-pass spend still allows continuation (no 2x run cap)"
else bad "repair budget: run cap must not block spec continuation"; cat "$work/repair_cap_budget.stderr"; fi

if bash "$root/scripts/test-opencode-provider-error.sh" >/dev/null 2>&1; then
  ok "provider-error helper tests"
else bad "provider-error helper tests"; bash "$root/scripts/test-opencode-provider-error.sh" | tail -5; fi

if grep -qE 'lint_status.*failed' "$root/scripts/opencode-spec-run.sh" \
  && grep -q 'provider_error' "$root/scripts/opencode-spec-run.sh" \
  && grep -q '#319' "$root/scripts/opencode-prompt.sh"; then
  ok "spec-run: repair gated on lint_status; prompt names issue fixtures"
else bad "spec-run repair gate / prompt fixture rule"; fi

sed -e 's/^work_type: docs$/work_type: code/' \
  -e '/^## Files$/a\
- Read: `tests/adopter-zero-touch/test_zero_touch.py`' \
  -e 's|cat factory/x/hello.md|python3 -m pytest tests/adopter-zero-touch/test_zero_touch.py::test_harness_no_such_node -xvs|' \
  tests/oc-spec/good-spec.md >"$work/ver-only.md"
printf 'Expected: harness classification only.\n' >>"$work/ver-only.md"
wrap "$work/ver-only.md" "$work/out-ver-only.txt"
mkdir -p "$work/ver-only-out"
if draft build --log "$work/out-ver-only.txt" --issue 7 --out-dir "$work/ver-only-out" --base "$repo" \
  2>"$work/ver-only.stderr" | grep -q failed \
  && grep -qx 'lint_status=ok' "$work/ver-only-out/spec-meta.txt" \
  && grep -qx 'failure_class=verify' "$work/ver-only-out/spec-meta.txt" \
  && [ ! -f "$work/ver-only-out/spec-lint-problems.txt" ]; then
  ok "build: verify-only failure is not lint (no repair trigger file)"
else bad "build: verify-only vs lint"; cat "$work/ver-only-out/spec-meta.txt" 2>/dev/null; fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]
