#!/usr/bin/env bash
# Test runner for scripts/factory-spec-check.py.
set -euo pipefail

cd "$(git rev-parse --show-toplevel)"

if ! python3 -c "import yaml" 2>/dev/null; then
  echo "PyYAML is required. Install factory deps in a venv, then re-run:" >&2
  echo "  python3 -m venv .venv && .venv/bin/pip install -r requirements-factory.txt && .venv/bin/python scripts/factory-spec-check.py ..." >&2
  echo "Or: pip install --user -r requirements-factory.txt  (if your Python allows it)" >&2
  exit 2
fi

read_expect() {
  local fixture="$1"
  head -n 1 "$fixture" | sed -n 's/^# spec-check-expect: //p'
}

read_mode() {
  local fixture="$1"
  sed -n '2,$p' "$fixture" | sed -n '1,3s/^# spec-check-mode: //p' | head -n 1
}

passed=0
failed=0
total=0
fixtures_dir="tests/specs"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# "Existing script" in ## Files is judged against the base branch, not HEAD: a build PR adds the
# scripts its own spec names, and CI checks out the PR merge commit. Base = merge base with the PR
# base branch (GITHUB_BASE_REF in CI, main locally), fetched shallow when missing; fall back to HEAD.
base_ref="${GITHUB_BASE_REF:-main}"
base_commit=""
if git rev-parse -q --verify "refs/remotes/origin/$base_ref^{commit}" >/dev/null; then
  base_commit="$(git merge-base HEAD "origin/$base_ref" 2>/dev/null || git rev-parse "origin/$base_ref")"
elif git fetch -q --depth=1 origin "$base_ref" 2>/dev/null; then
  base_commit="$(git merge-base HEAD FETCH_HEAD 2>/dev/null || git rev-parse FETCH_HEAD)"
fi
base_scripts="$tmp/base-scripts.txt"
if [ -n "$base_commit" ]; then
  git ls-tree -r --name-only "$base_commit" -- scripts/ >"$base_scripts"
else
  echo "note: base branch $base_ref not found; judging existing scripts against HEAD" >&2
  git ls-tree -r --name-only HEAD -- scripts/ >"$base_scripts"
fi
[ -s "$base_scripts" ] || { echo "could not list base branch scripts" >&2; exit 2; }

# Derive the scripts a pass fixture plans to Create (its own ## Files Create:/Add:/New: lines),
# the set that is "new at approval" for that fixture (#145). Only scripts/ paths are candidates.
derive_new_scripts() { # <fixture>
  awk '
    /^##[ \t]+Files[ \t]*$/ { in_files = 1; next }
    /^##[ \t]/ { in_files = 0 }
    in_files && /^[ \t]*-[ \t]+(Create|Add|New):/ {
      line = $0
      while (match(line, /`[^`]*`/)) {
        p = substr(line, RSTART + 1, RLENGTH - 2)
        if (p ~ /^scripts\//) print p
        line = substr(line, RSTART + RLENGTH)
      }
    }
  ' "$1"
}

# Build a fixture's base-scripts list with its own Create:/Add:/New: scripts removed from it.
derive_fixture_base() { # <fixture> [base-list] -> prints base list path (derived)
  local fixture="$1" base="${2:-$base_scripts}" name new out
  name="$(basename "$fixture")"
  new="$(derive_new_scripts "$fixture")"
  if [ -z "$new" ]; then
    printf '%s\n' "$base"
    return
  fi
  out="$tmp/base-$name.txt"
  printf '%s\n' $new | grep -vxF -f - "$base" >"$out" || true
  printf '%s\n' "$out"
}

for fixture in "$fixtures_dir"/*.md; do
  [ -f "$fixture" ] || continue
  total=$((total + 1))
  name="$(basename "$fixture")"

  set +e
  # Each fixture's own ## Files Create:/Add:/New: scripts are "new at approval" for that fixture
  # and are removed from its base list. Self-maintaining: once a script the fixture's spec planned
  # lands on main, the fixture already names it, so it stays green (#145). Removes only a fixture's
  # own Create:/Add:/New: paths, never Change: paths or paths absent from its own ## Files.
  fixture_base="$(derive_fixture_base "$fixture")"
  mode_args=()
  mode="$(read_mode "$fixture")"
  if [ -n "$mode" ]; then mode_args=(--mode "$mode"); fi
  output="$(python3 scripts/factory-spec-check.py "${mode_args[@]}" --base-scripts "$fixture_base" "$fixture" 2>&1)"
  rc=$?
  set -e

  case "$name" in
    pass-*)
      if [ "$rc" -eq 0 ] && printf '%s\n' "$output" | grep -q "^OK $fixture\$"; then
        echo "PASS  $name"
        passed=$((passed + 1))
      else
        echo "FAIL  $name (expected exit 0, got $rc)"
        echo "$output" | head -5
        failed=$((failed + 1))
      fi
      ;;
    fail-*)
      expect="$(read_expect "$fixture")"
      if [ -z "$expect" ]; then
        echo "FAIL  $name (missing first-line '# spec-check-expect: ...')"
        failed=$((failed + 1))
        continue
      fi
      if [ "$rc" -eq 0 ]; then
        echo "FAIL  $name (expected non-zero exit, got 0)"
        failed=$((failed + 1))
      elif printf '%s\n' "$output" | grep -Fq "$expect"; then
        echo "PASS  $name"
        passed=$((passed + 1))
      else
        echo "FAIL  $name (expected message containing: $expect)"
        echo "$output" | head -5
        failed=$((failed + 1))
      fi
      ;;
    *)
      echo "SKIP  $name (unknown prefix)"
      total=$((total - 1))
      ;;
  esac
done

# A new script already on the branch but not on base (a build PR's own new script) still passes.
# A non-protected existing script on the base list may now be listed as a Change. A protected
# spend/security script on the base list (or tracked on HEAD with no list) still fails.
case_rc() { # <name> <want: ok|fail> [fail-needle] <args...>
  local name="$1" want="$2" needle="" out rc
  shift 2
  if [ "$want" = fail ]; then needle="$1"; shift; fi
  total=$((total + 1))
  set +e
  out="$(python3 scripts/factory-spec-check.py "$@" 2>&1)"
  rc=$?
  set -e
  if { [ "$want" = ok ] && [ "$rc" -eq 0 ]; } \
    || { [ "$want" = fail ] && [ "$rc" -ne 0 ] && printf '%s\n' "$out" | grep -Fq "$needle"; }; then
    echo "PASS  $name"
    passed=$((passed + 1))
  else
    echo "FAIL  $name (want $want, got exit $rc)"
    echo "$out" | head -5
    failed=$((failed + 1))
  fi
}
branch_spec="$tmp/branch-new-script.md"
sed 's#`scripts/widget-audit.sh`#`scripts/test-spec-check.sh`#' "$fixtures_dir/pass-files-hyphenated-script.md" >"$branch_spec"
grep -qxF 'scripts/test-spec-check.sh' "$base_scripts" || echo 'scripts/test-spec-check.sh' >>"$base_scripts"
grep -vxF 'scripts/test-spec-check.sh' "$base_scripts" >"$tmp/base-without.txt"
case_rc "base-scripts: script on branch, not on base -> passes" ok --base-scripts "$tmp/base-without.txt" "$branch_spec"
case_rc "base-scripts: non-protected script on base -> allowed" ok --base-scripts "$base_scripts" "$branch_spec"
case_rc "no base-scripts: non-protected script tracked on HEAD -> allowed" ok "$branch_spec"
prot_spec="$tmp/branch-protected-script.md"
sed 's#`scripts/widget-audit.sh`#`scripts/factory-predict-cost.py`#' "$fixtures_dir/pass-files-hyphenated-script.md" \
  | sed 's/Create:/Change:/' >"$prot_spec"
case_rc "base-scripts: protected script on base -> fails" fail "change to a protected spend/security script" --base-scripts "$base_scripts" "$prot_spec"
case_rc "no base-scripts: protected script tracked on HEAD -> fails" fail "change to a protected spend/security script" "$prot_spec"

# Rot test (#145): a regression fixture whose approved spec's Create: scripts already exist on the
# base list (simulating a merge that landed them) must still pass, because the derivation removes
# the fixture's own Create: paths from its base list. This is the exact rot that turned pr-check red.
rot_fixture="$fixtures_dir/pass-regression-issue-30-amended.md"
rot_base="$tmp/rot-base.txt"
cat "$base_scripts" >"$rot_base"
printf '%s\n' scripts/factory-usage.py scripts/factory-run-end.sh scripts/test-run-end.sh >>"$rot_base"
sort -u -o "$rot_base" "$rot_base"
rot_derived="$(derive_fixture_base "$rot_fixture" "$rot_base")"
total=$((total + 1))
set +e
rot_out="$(python3 scripts/factory-spec-check.py --base-scripts "$rot_derived" "$rot_fixture" 2>&1)"
rot_rc=$?
set -e
if [ "$rot_rc" -eq 0 ] && printf '%s\n' "$rot_out" | grep -q "^OK $rot_fixture\$"; then
  echo "PASS  regression rot: fixture passes once its Create: scripts exist on base"
  passed=$((passed + 1))
else
  echo "FAIL  regression rot (expected exit 0, got $rot_rc)"
  echo "$rot_out" | head -5
  failed=$((failed + 1))
fi

# Grandfather: approved legacy multi-section specs (files or comment text, #393).
for legacy in factory/specs/issue-33.md factory/specs/issue-58.md factory/specs/issue-61.md \
              factory/specs/issue-145.md factory/specs/issue-318.md; do
  if [ ! -f "$legacy" ]; then continue; fi
  total=$((total + 1))
  set +e
  legacy_out="$(python3 scripts/factory-spec-check.py "$legacy" 2>&1)"
  legacy_rc=$?
  set -e
  if [ "$legacy_rc" -eq 0 ] && printf '%s\n' "$legacy_out" | grep -q "^OK $legacy\$"; then
    echo "PASS  legacy approved spec $(basename "$legacy")"
    passed=$((passed + 1))
  else
    echo "FAIL  legacy approved spec $(basename "$legacy") (expected OK, got $legacy_rc)"
    echo "$legacy_out" | head -5
    failed=$((failed + 1))
  fi
done

# Legacy approved specs still enforce Files path policy (forbidden owner path).
forbid_legacy="$fixtures_dir/fail-files-forbidden-path.md"
if [ -f "$forbid_legacy" ]; then
  total=$((total + 1))
  set +e
  forbid_out="$(python3 scripts/factory-spec-check.py "$forbid_legacy" 2>&1)"
  forbid_rc=$?
  set -e
  if [ "$forbid_rc" -ne 0 ] && printf '%s\n' "$forbid_out" | grep -qi 'opencode.json'; then
    echo "PASS  legacy approved spec with opencode.json in Files fails path policy"
    passed=$((passed + 1))
  else
    echo "FAIL  legacy approved forbidden path (expected fail on opencode.json, got $forbid_rc)"
    echo "$forbid_out" | head -5
    failed=$((failed + 1))
  fi
fi

# Backdated approved_at cannot grandfather outside factory/specs/.
back_fix="$fixtures_dir/fail-grandfather-backdated-outcome.md"
if [ -f "$back_fix" ]; then
  total=$((total + 1))
  set +e
  back_out="$(python3 scripts/factory-spec-check.py "$back_fix" 2>&1)"
  back_rc=$?
  set -e
  if [ "$back_rc" -ne 0 ] && printf '%s\n' "$back_out" | grep -q 'exactly 5 sections'; then
    echo "PASS  backdated legacy layout in tests/specs is not grandfathered"
    passed=$((passed + 1))
  else
    echo "FAIL  backdated grandfather bypass (expected section error, got $back_rc)"
    echo "$back_out" | head -5
    failed=$((failed + 1))
  fi
fi

# Post-cutover approved spec with six sections is not grandfathered.
six_fix="$fixtures_dir/fail-six-section-new-approved.md"
if [ -f "$six_fix" ]; then
  total=$((total + 1))
  set +e
  six_out="$(python3 scripts/factory-spec-check.py "$six_fix" 2>&1)"
  six_rc=$?
  set -e
  if [ "$six_rc" -ne 0 ] && printf '%s\n' "$six_out" | grep -q 'exactly 5 sections'; then
    echo "PASS  post-cutover six-section approved spec fails section count"
    passed=$((passed + 1))
  else
    echo "FAIL  six-section new approved (expected section error, got $six_rc)"
    echo "$six_out" | head -5
    failed=$((failed + 1))
  fi
fi

# Unquoted colon in title: auto-normalized (#189).
colon_fixture="$fixtures_dir/pass-title-unquoted-colon.md"
if [ -f "$colon_fixture" ]; then
  total=$((total + 1))
  set +e
  colon_out="$(python3 scripts/factory-spec-check.py "$colon_fixture" 2>&1)"
  colon_rc=$?
  set -e
  if [ "$colon_rc" -eq 0 ]; then
    echo "PASS  pass-title-unquoted-colon (YAML title with colon)"
    passed=$((passed + 1))
  else
    echo "FAIL  pass-title-unquoted-colon (expected exit 0, got $colon_rc)"
    echo "$colon_out" | head -5
    failed=$((failed + 1))
  fi
fi

# Unquoted colon in title: every spec front-matter parser path agrees (#337).
total=$((total + 1))
set +e
parser_paths_out="$(python3 - <<'PY'
import importlib.util
import sys
from pathlib import Path

root = Path(".").resolve()
sys.path.insert(0, str(root / "scripts"))
spec_path = root / "tests/specs/pass-title-unquoted-colon.md"
text = spec_path.read_text(encoding="utf-8")
rest = text.split("<!-- factory-spec v1 -->", 1)[-1].lstrip("\n")

from factory_spec_front_matter import split_front_matter as shared_split

def load(name, file):
    spec = importlib.util.spec_from_file_location(name, root / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod

check = load("factory_spec_check_mod_393", "factory-spec-check.py")
predict = load("factory_predict_cost", "factory-predict-cost.py")
run_start = load("factory_run_start", "factory-run-start.py")
file_scope = load("factory_file_scope", "factory-file-scope.py")

want_title = "Site data: collect run records from issue comments"
paths = []

def title_from(fm):
    return fm.get("title") if isinstance(fm, dict) and "__yaml_error__" not in fm else None

fm, _, _ = shared_split(rest)
paths.append(("factory_spec_front_matter", title_from(fm)))
fm, _ = check.split_front_matter(rest)
paths.append(("factory-spec-check", title_from(fm)))
prefix, body = predict.split_marker(text)
fm, _ = predict.split_front_matter(body)
paths.append(("factory-predict-cost", title_from(fm)))
fm, _ = run_start.split_front_matter(rest)
paths.append(("factory-run-start", title_from(fm)))
paths.append(("factory-file-scope", file_scope.spec_issue(text) or None))
assert file_scope.spec_issue(text) == "189", file_scope.spec_issue(text)

for name, got in paths:
    if name == "factory-file-scope":
        assert got == "189", (name, got)
        continue
    assert got == want_title, (name, got)
print("ok")
PY
)"
parser_paths_rc=$?
set -e
if [ "$parser_paths_rc" -eq 0 ] && [ "$parser_paths_out" = ok ]; then
  echo "PASS  unquoted-colon title parses the same on all front-matter paths"
  passed=$((passed + 1))
else
  echo "FAIL  unquoted-colon title parses the same on all front-matter paths (exit $parser_paths_rc)"
  echo "$parser_paths_out" | head -8
  failed=$((failed + 1))
fi

# Shared front-matter helpers (#189, #161): colon quoting and duplicate-key detection.
total=$((total + 1))
set +e
fm_out="$(python3 - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path("scripts").resolve()))
from factory_spec_front_matter import (
    duplicate_scalar_keys,
    normalize_front_matter_raw,
    parse_front_matter_raw,
)
raw = "title: Site: half\nrisk: normal\nrisk: high\n"
assert duplicate_scalar_keys(raw) == ["risk"], duplicate_scalar_keys(raw)
norm = normalize_front_matter_raw(raw)
assert "title: 'Site: half'" in norm, norm
data, err = parse_front_matter_raw("issue: 1\ntitle: ok\nrisk: normal\ncomplexity: simple\n")
assert err is None and data and data.get("issue") == 1
print("ok")
PY
)"
fm_rc=$?
set -e
if [ "$fm_rc" -eq 0 ] && [ "$fm_out" = ok ]; then
  echo "PASS  factory_spec_front_matter helpers (duplicate keys, colon normalize)"
  passed=$((passed + 1))
else
  echo "FAIL  factory_spec_front_matter helpers (exit $fm_rc)"
  echo "$fm_out" | head -5
  failed=$((failed + 1))
fi

# #404: Verification path existence uses --repo-root; grep \\. escapes normalize to real paths.
escaped="$fixtures_dir/pass-verification-escaped-grep-path.md"
if [ -f "$escaped" ]; then
  total=$((total + 1))
  set +e
  esc_out="$(python3 scripts/factory-spec-check.py --repo-root "$(pwd)" "$escaped" 2>&1)"
  esc_rc=$?
  set -e
  if [ "$esc_rc" -eq 0 ] && printf '%s\n' "$esc_out" | grep -q "^OK $escaped\$"; then
    echo "PASS  pass-verification-escaped-grep-path (#404)"
    passed=$((passed + 1))
  else
    echo "FAIL  pass-verification-escaped-grep-path (exit $esc_rc)"
    echo "$esc_out" | head -5
    failed=$((failed + 1))
  fi
fi

ws_ok="$tmp/pass-workspace-path.md"
cat >"$ws_ok" <<'SPEC'
<!-- factory-spec v1 -->
---
spec_version: 1
issue: 1
title: Verification path exists in workspace only
status: draft
complexity: simple
complexity_reason: test
risk: trivial
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: test
predicted_tokens_in: 1000
predicted_tokens_cached: 800
predicted_tokens_out: 100
predicted_cost_usd: 0.001
budget_cap_usd: 1.00
price_table_version: 2026-11-01
approved_by: null
approved_at: null
drafted_by: oc-spec-run
---
## Goal
Check factory doc exists.

## Files
- Read: `README.md`

## Acceptance Criteria
- [ ] Doc exists.

## Verification
```bash
test -f .factory/FACTORY.md
```
Expected: ok.

## Out of Scope
None.
SPEC
total=$((total + 1))
set +e
ws_out="$(python3 scripts/factory-spec-check.py --repo-root "$(pwd)" "$ws_ok" 2>&1)"
ws_rc=$?
set -e
if [ "$ws_rc" -eq 0 ] && printf '%s\n' "$ws_out" | grep -q "^OK $ws_ok\$"; then
  echo "PASS  Verification path in repo root but not listed in Files (#404)"
  passed=$((passed + 1))
else
  echo "FAIL  workspace path allowed when file exists (#404)"
  echo "$ws_out" | head -5
  failed=$((failed + 1))
fi

ws_miss="$tmp/fail-workspace-missing.md"
sed 's#\.factory/FACTORY\.md#does-not-exist-404.md#' "$ws_ok" >"$ws_miss"
total=$((total + 1))
set +e
ws_miss_out="$(python3 scripts/factory-spec-check.py --repo-root "$(pwd)" "$ws_miss" 2>&1)"
ws_miss_rc=$?
set -e
if [ "$ws_miss_rc" -ne 0 ] && printf '%s\n' "$ws_miss_out" | grep -q 'not in the repo or the ## Files list'; then
  echo "PASS  Verification path absent from workspace and Files (#404)"
  passed=$((passed + 1))
else
  echo "FAIL  workspace missing path (expected fail, got $ws_miss_rc)"
  echo "$ws_miss_out" | head -5
  failed=$((failed + 1))
fi

# /oc runtime: grandfather tracked legacy specs in the product repo, not the template ROOT.
legacy_src="factory/specs/issue-58.md"
if [ -f "$legacy_src" ]; then
  product="$tmp/product-grandfather-88"
  rm -rf "$product"
  mkdir -p "$product/factory/specs"
  printf '%s\n' '# product' >"$product/README.md"
  cat >"$product/factory/specs/issue-88.md" <<'LEGACY'
<!-- factory-spec v1 -->
---
spec_version: 1
issue: 88
title: Legacy layout in product repo
status: approved
complexity: simple
complexity_reason: test
risk: trivial
work_type: docs
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: test
predicted_tokens_in: 1000
predicted_tokens_cached: 800
predicted_tokens_out: 100
predicted_cost_usd: 0.001
budget_cap_usd: 1.00
price_table_version: 2026-11-01
approved_by: grok-bot (simple+trivial)
approved_at: 2026-11-02T12:00:00Z
drafted_by: grok-bot
---
## Outcome
Product-tracked legacy spec for /oc runtime grandfather.

## Context
Fixture only.

## Scope
- Read `README.md`

## Verification
```bash
test -f README.md
```
Expected: ok.

## Files
- Read: `README.md`
LEGACY
  git -C "$product" init -q
  git -C "$product" -c user.email=adopter@example.invalid -c user.name=adopter \
    add factory/specs/issue-88.md
  git -C "$product" -c user.email=adopter@example.invalid -c user.name=adopter \
    commit -q -m "legacy spec"

  total=$((total + 1))
  set +e
  gf_out="$(python3 scripts/factory-spec-check.py --repo-root "$product" \
    "$product/factory/specs/issue-88.md" 2>&1)"
  gf_rc=$?
  set -e
  if [ "$gf_rc" -eq 0 ] && printf '%s\n' "$gf_out" | grep -q "issue-88.md"; then
    echo "PASS  legacy spec grandfathered via --repo-root (product tracked)"
    passed=$((passed + 1))
  else
    echo "FAIL  legacy spec grandfathered via --repo-root (rc=$gf_rc)"
    echo "$gf_out" | head -5
    failed=$((failed + 1))
  fi

  total=$((total + 1))
  product_ut="$tmp/product-grandfather-untracked"
  rm -rf "$product_ut"
  mkdir -p "$product_ut/factory/specs"
  printf '%s\n' '# product' >"$product_ut/README.md"
  cp "$product/factory/specs/issue-88.md" "$product_ut/factory/specs/issue-88.md"
  git -C "$product_ut" init -q
  set +e
  gf_bad="$(python3 scripts/factory-spec-check.py --repo-root "$product_ut" \
    "$product_ut/factory/specs/issue-88.md" 2>&1)"
  gf_bad_rc=$?
  set -e
  if [ "$gf_bad_rc" -ne 0 ] \
    && printf '%s\n' "$gf_bad" | grep -Eq 'exactly 5 sections|must be ## Goal'; then
    echo "PASS  untracked legacy spec in product repo not grandfathered"
    passed=$((passed + 1))
  else
    echo "FAIL  untracked legacy product spec (expected section error, got $gf_bad_rc)"
    echo "$gf_bad" | head -5
    failed=$((failed + 1))
  fi
fi

total=$((total + 1))
if bash scripts/test-opencode-spec-verify-main.sh >/dev/null 2>&1; then
  echo "PASS  opencode-spec-verify-main (#382)"
  passed=$((passed + 1))
else
  echo "FAIL  opencode-spec-verify-main (#382)"
  bash scripts/test-opencode-spec-verify-main.sh 2>&1 | tail -5
  failed=$((failed + 1))
fi

total=$((total + 1))
if python3 - <<'PY'
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "factory_spec_check", "scripts/factory-spec-check.py"
)
sc = importlib.util.module_from_spec(spec)
assert spec.loader
sys.modules["factory_spec_check"] = sc
spec.loader.exec_module(sc)

issue = "Verification: the #319 and #269 fixtures."
spec = Path("tests/specs/pass-valid.md").read_text(encoding="utf-8")
body = sc.strip_comment_wrapper(spec)
errs = sc.validate_text(body, issue_body=issue)
assert any("319" in e and "269" in e for e in errs), errs
fixed = body.replace(
    "```bash\ntrue\n```",
    "```bash\npython3 -m pytest tests/test_label.py::test_issue_319_fixture\n"
    "python3 -m pytest tests/test_label.py::test_issue_269_fixture\n```",
)
errs_ok = sc.validate_text(fixed, issue_body=issue)
assert not any("issue names" in e for e in errs_ok), errs_ok
PY
then
  echo "PASS  issue-grounded Verification lint (#371)"
  passed=$((passed + 1))
else
  echo "FAIL  issue-grounded Verification lint (#371)"
  failed=$((failed + 1))
fi

echo ""
echo "Results: $passed passed, $failed failed, $total total"
if [ "$failed" -gt 0 ]; then
  exit 1
fi
