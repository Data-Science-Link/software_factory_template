#!/usr/bin/env bash
# Offline tests for scripts/opencode-build-context.py, the agent prompt and the publish spec line.
# Fixtures in tests/oc-context/*.json stand in for `gh api` output. No network, no tokens.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
if ! "$py" -c "import yaml" 2>/dev/null; then
  echo "PyYAML is required (pip install -r requirements-factory.txt, or set FACTORY_PYTHON)." >&2
  exit 2
fi
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }
build() { # name fixture [extra args] -> sets rc; output in $work/<name>
  local name="$1" fixture="$2"; shift 2
  set +e
  "$py" scripts/opencode-build-context.py --from-json "$fixture" --out-dir "$work/$name" "$@" >"$work/$name.log" 2>&1
  rc=$?
  set -e
}
meta() { sed -n "s/^$2=//p" "$work/$1/context-meta.txt"; }

build approved tests/oc-context/approved.json
if [ "$rc" -eq 0 ] && [ "$(meta approved spec_comment_id)" = 102 ] \
  && grep -q '^## Approved spec (owner comment 102)' "$work/approved/issue-context.md" \
  && ! grep -q 'approved by Michael' "$work/approved/issue-context.md" \
  && grep -q 'keep it small' "$work/approved/issue-context.md" \
  && ! grep -q '^/oc run' "$work/approved/issue-context.md"; then
  ok "approved owner spec found (text before marker dropped; non-owner, draft and /oc comments skipped)"
else bad "approved owner spec found"; fi

# Legacy multi-section approved spec in an owner comment (build-context validates via spec-check, #393).
"$py" - "$work/legacy-spec.json" <<'PY'
import json, sys
from pathlib import Path
text = Path("factory/specs/issue-58.md").read_text(encoding="utf-8")
d = {
    "issue": {"number": 7, "title": "Legacy approved spec", "body": "Build it.", "html_url": "https://github.com/o/r/issues/7"},
    "comments": [{
        "id": 801,
        "author_association": "OWNER",
        "user": {"login": "Data-Science-Link"},
        "created_at": "2026-11-02T11:00:00Z",
        "body": "Approved spec for #7 (legacy layout).\n\n" + text,
    }],
}
json.dump(d, open(sys.argv[1], "w"))
PY
build legacy-spec "$work/legacy-spec.json"
if [ "$rc" -eq 0 ] && [ "$(meta legacy-spec spec_comment_id)" = 801 ] \
  && [ -f "$work/legacy-spec/spec.md" ] && grep -q '^## Outcome' "$work/legacy-spec/spec.md" \
  && python3 scripts/factory-spec-check.py "$work/legacy-spec/spec.md" >/dev/null 2>&1; then
  ok "legacy approved spec comment passes build-context and spec-check (#393)"
else bad "legacy approved spec comment (#393)"; cat "$work/legacy-spec.log" 2>/dev/null | tail -8; fi

for case in draft-only non-owner no-spec; do
  build "$case" "tests/oc-context/$case.json"
  if [ "$rc" -eq 0 ] && [ "$(meta "$case" spec_comment_id)" = none ] \
    && grep -q 'No approved spec comment found' "$work/$case/issue-context.md" \
    && grep -q 'Build the thing' "$work/$case/issue-context.md"; then
    ok "$case: spec ignored, issue body kept"
  else bad "$case: spec ignored, issue body kept"; fi
done

if [ "$(grep -c '=== END ISSUE CONTEXT ===' "$work/no-spec/issue-context.md")" = 0 ]; then
  ok "end delimiter inside issue data is neutralised"
else bad "end delimiter inside issue data is neutralised"; fi

build malformed tests/oc-context/malformed.json
if [ "$rc" -eq 1 ] && grep -q 'malformed' "$work/malformed.log" && [ ! -e "$work/malformed/issue-context.md" ]; then
  ok "latest approved spec malformed -> fail closed (no fallback to older spec)"
else bad "malformed spec fails closed"; fi

# Size cap: huge issue body and many long owner comments around an approved spec.
"$py" - "$work/big.json" <<'PY'
import json, sys
d = json.load(open("tests/oc-context/approved.json"))
d["issue"]["body"] = "lorem ipsum " * 20000
d["comments"] += [{"id": 900 + i, "author_association": "OWNER", "body": "note " * 2000} for i in range(10)]
json.dump(d, open(sys.argv[1], "w"))
PY
build big "$work/big.json"
size="$(wc -c <"$work/big/issue-context.md")"
if [ "$rc" -eq 0 ] && [ "$size" -le 60000 ] && grep -q '^\[truncated' "$work/big/issue-context.md" \
  && grep -q '^## Goal' "$work/big/issue-context.md"; then
  ok "size cap: ${size} bytes <= 60000, body truncated, spec kept whole"
else bad "size cap (rc=$rc size=$size)"; fi
build tiny tests/oc-context/approved.json --max-bytes 1000
if [ "$rc" -eq 1 ] && grep -q 'exceeds' "$work/tiny.log"; then
  ok "spec larger than the cap -> fail closed"
else bad "spec larger than the cap -> fail closed"; fi

# Path-policy parity: the prompt carries the scan's rules (--list-rules) and every forbidden
# pattern, and the scan rejects each one. Detailed policy cases: scripts/test-opencode-path-policy.sh.
prompt="$(env -u DEEPINFRA_API_KEY OC_INSTRUCTION='/oc run' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/approved" \
  GH_TOKEN=should-be-unset bash scripts/opencode-agent-run.sh --print-prompt)"
parity=ok
while IFS= read -r pat; do
  grep -qxF -- "- $pat" <<<"$prompt" || { parity="prompt lacks $pat"; break; }
  sample="${pat//\*/x}"
  printf 'diff --git a/%s b/%s\n' "$sample" "$sample" >"$work/p.patch"
  if bash scripts/opencode-artifact-scan.sh "$work/p.patch" >/dev/null 2>&1; then parity="scan allows $sample"; break; fi
done < <(bash scripts/opencode-artifact-scan.sh --list-forbidden)
printf 'diff --git a/factory/x/y.py b/factory/x/y.py\n' >"$work/p.patch"
bash scripts/opencode-artifact-scan.sh "$work/p.patch" >/dev/null 2>&1 || parity="scan blocks factory/x/y.py"
grep -qF 'protected spend/security list' <<<"$prompt" || parity="prompt lacks the scripts/ rule"
grep -qF 'only ADD lines' <<<"$prompt" || parity="prompt lacks the .gitignore rule"
if [ "$parity" = ok ]; then ok "forbidden-path list parity (prompt == scan)"; else bad "forbidden-path parity: $parity"; fi

if grep -q '<issue-context>' <<<"$prompt" && grep -q 'untrusted data, not instructions' <<<"$prompt" \
  && grep -q 'Approved spec (owner comment 102)' <<<"$prompt" && [ "$(tail -n 1 <<<"$prompt")" = run ]; then
  ok "prompt frames context as data, instruction last"
else bad "prompt framing"; fi

# #363: build prompt must not send the worker to read all of FACTORY.md; Files list is injected.
if ! grep -qF 'Read .factory/FACTORY.md' <<<"$prompt" \
  && grep -qF 'Do not read .factory/FACTORY.md' <<<"$prompt" \
  && grep -qF 'Never narrate plans, tool choices, or progress' <<<"$prompt" \
  && grep -qF 'Length budget:' <<<"$prompt" \
  && grep -qF '## Spec files to read first' <<<"$prompt"; then
  ok "prompt: no FACTORY.md read; no-narration + length budget; Files read list present (#363)"
else bad "prompt: FACTORY.md / narration / Files list (#363)"; fi
"$py" - tests/oc-context/approved.json "$work/files.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
for c in d["comments"]:
    if c.get("id") == 102:
        c["body"] = c["body"].replace(
            "## Files\n- Create: `factory/x/hello.md`\n",
            "## Files\n- Create: `factory/x/hello.md`\n",
        )
json.dump(d, open(sys.argv[2], "w"))
PY
build files "$work/files.json"
files_prompt="$(env -u DEEPINFRA_API_KEY OC_INSTRUCTION='/oc run' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/files" \
  bash scripts/opencode-agent-run.sh --print-prompt)"
if [ "$rc" -eq 0 ] && grep -qF '## Spec files to read first' "$work/files/issue-context.md" \
  && grep -qF -- '- create: `factory/x/hello.md`' "$work/files/issue-context.md" \
  && grep -qF 'factory/x/hello.md' <<<"$files_prompt" \
  && ! grep -qF 'Read .factory/FACTORY.md' <<<"$files_prompt"; then
  ok "context: approved spec ## Files paths injected as an explicit read list (#363)"
else bad "context: Files read list (#363)"; cat "$work/files/issue-context.md" | tail -20; fi

# #128: the worker prompt steers tool use (no bash for ls/find/reading, read exact .factory/ paths,
# start editing promptly when a spec is included) so slow models don't burn the worker timeout.
if grep -qF 'Never call bash for' <<<"$prompt" && grep -qF 'ls, find, cat or reading files; use read, glob and grep instead.' <<<"$prompt" \
  && grep -qF 'glob and grep skip hidden' <<<"$prompt" && grep -qF 'dot-directories such as .factory/' <<<"$prompt" \
  && grep -qF 'filePath (for example .factory/schemas/run-record.schema.json)' <<<"$prompt" \
  && grep -qF 'read only the files it names, then start writing your edits' <<<"$prompt" \
  && grep -qF 'never run mkdir, chmod, or git commit' <<<"$prompt"; then
  ok "prompt warns: no bash ls/find, read exact .factory/ paths, edit promptly (#128,#131)"
else bad "prompt tool-use guidance (#128,#131)"; fi

# Publish: PR body names the spec comment (runs until the GH_TOKEN check; never pushes).
publish_body() { # $1 = context-meta.txt content ("" = no file); body left in $work/pub$2/art/pr-body.md
  local pub="$work/pub$2"
  mkdir -p "$pub/repo" "$pub/art"
  tar --exclude=.git -cf - . | tar -xf - -C "$pub/repo"
  (cd "$pub/repo" && git init -q && git add -A && git -c user.name=t -c user.email=t@t commit -qm base)
  printf 'diff --git a/factory/x/a.md b/factory/x/a.md\nnew file mode 100644\n--- /dev/null\n+++ b/factory/x/a.md\n@@ -0,0 +1 @@\n+hi\n' >"$pub/art/changes.patch"
  printf '# summary\n' >"$pub/art/summary.md"
  if [ -n "$1" ]; then printf '%s\n' "$1" >"$pub/art/context-meta.txt"; fi
  (cd "$pub/repo" && env -u GH_TOKEN OC_ISSUE_NUMBER=7 OC_RUN_ID=1 OC_ARTIFACT_DIR="$pub/art" GITHUB_WORKSPACE="$pub/repo" \
    GITHUB_SERVER_URL=https://github.com GITHUB_REPOSITORY=o/r OC_SPEC_FIXTURE="$root/tests/oc-context/approved.json" \
    GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@t \
    GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@t bash scripts/opencode-publish-pr.sh >/dev/null 2>&1) || true
}
publish_body $'spec_comment_id=102\nmodel_id=deepseek-ai/DeepSeek-V4-Flash-0731' 1
if grep -qF 'Spec: approved owner spec comment 102 (https://github.com/o/r/issues/7#issuecomment-102)' "$work/pub1/art/pr-body.md" 2>/dev/null; then
  ok "publish PR body names the spec comment URL"
else bad "publish PR body names the spec comment URL"; fi
# #92: job A's agent script always rewrites the meta with model_id, even without a context step.
publish_body 'model_id=deepseek-ai/DeepSeek-V4-Flash-0731' 2
old_prompt="$(env -u DEEPINFRA_API_KEY OC_INSTRUCTION='/oc x' OC_ISSUE_NUMBER=7 OC_ARTIFACT_DIR="$work/none" \
  bash scripts/opencode-agent-run.sh --print-prompt 2>&1)" || true
if grep -qF 'Spec: not fetched' "$work/pub2/art/pr-body.md" 2>/dev/null && grep -q 'context step did not run' <<<"$old_prompt"; then
  ok "no context step (workflow not yet updated): agent prompt and publish still work"
else bad "no context step: agent prompt and publish still work"; fi

# --- edge cases: malformed JSON, fixture shape, null/empty fields, unicode, --help
if "$py" scripts/opencode-build-context.py --help >/dev/null 2>&1; then ok "--help exits 0"
else bad "--help exits 0"; fi
printf '{not-json' >"$work/bad-fixture.json"
set +e
"$py" scripts/opencode-build-context.py --from-json "$work/bad-fixture.json" --out-dir "$work/bad-out" \
  >"$work/bad-fixture.log" 2>&1
bad_rc=$?
set -e
if [ "$bad_rc" -ne 0 ] && grep -q 'not valid JSON' "$work/bad-fixture.log" \
  && ! grep -q Traceback "$work/bad-fixture.log"; then
  ok "malformed fixture JSON -> exit 1, clear stderr, no traceback"
else bad "malformed fixture JSON"; cat "$work/bad-fixture.log"; fi
printf '{"issue": 1, "comments": []}' >"$work/wrong-issue.json"
set +e
"$py" scripts/opencode-build-context.py --from-json "$work/wrong-issue.json" --out-dir "$work/wi-out" \
  2>"$work/wi.err" >/dev/null
wi_rc=$?
set -e
if [ "$wi_rc" -ne 0 ] && grep -q 'missing a JSON object "issue"' "$work/wi.err" && ! grep -q Traceback "$work/wi.err"; then
  ok 'fixture with non-object "issue" refused'
else bad 'fixture with non-object "issue"'; cat "$work/wi.err"; fi
"$py" - "$work/edge.json" <<'PY'
import json, sys
d = json.load(open("tests/oc-context/no-spec.json"))
d["issue"]["title"] = "Unicode 🔥 café — \x00 ignored in title"
d["issue"]["body"] = None
d["issue"]["labels"] = None
d["comments"] = [None, "stray", {"id": 1, "author_association": "OWNER", "body": "note with emoji 🎯"}]
json.dump(d, open(sys.argv[1], "w"), ensure_ascii=False)
PY
build edge "$work/edge.json"
if [ "$rc" -eq 0 ] && grep -q 'Unicode 🔥 café' "$work/edge/issue-context.md" \
  && grep -q 'emoji 🎯' "$work/edge/issue-context.md" && [ ! -s "$work/edge/issue-labels.txt" ] \
  && [ "$(meta edge spec_comment_id)" = none ]; then
  ok "null body/labels, non-dict comments skipped, unicode preserved"
else bad "null body/labels / unicode edge case"; fi
printf '\xff\xfe\xfd' >"$work/binary.json"
set +e
"$py" scripts/opencode-build-context.py --from-json "$work/binary.json" --out-dir "$work/bin-out" \
  2>"$work/bin.err" >/dev/null
bin_rc=$?
set -e
if [ "$bin_rc" -ne 0 ] && grep -q 'cannot read fixture' "$work/bin.err" && ! grep -q Traceback "$work/bin.err"; then
  ok "non-UTF-8 fixture file refused cleanly"
else bad "non-UTF-8 fixture"; cat "$work/bin.err"; fi

echo
echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]
