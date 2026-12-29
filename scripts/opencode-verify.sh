#!/usr/bin/env bash
# Run the approved spec's Verification commands after the worker finishes and save the output as
# evidence for the PR body (#76, #80). Script only: the model never runs these commands and never
# writes the evidence. The worker's own shell stays git-only (opencode.json).
#
#   opencode-verify.sh --spec <spec.md> --base <checkout> --patch <changes.patch> --out <evidence.md>
#                      [--timeout <seconds>]
#
# Commands: the first ```bash (or ```sh) block under "## Verification" in the spec, i.e. the
# owner-approved text written by scripts/opencode-build-context.py, never anything from the worker.
# Tree: a scratch copy of <base>'s HEAD commit (git archive, so nothing untracked comes along) with
# the patch applied and committed on top; HEAD~1 is the base. There is no origin remote.
# Sandbox (OC_VERIFY_SANDBOX, default "user"): a separate unprivileged user (OC_VERIFY_USER,
# default ocverify) with an EMPTY environment, so no token or API key is in reach, not even via
# /proc of the parent processes (other uid). "none" runs as the current user with an empty
# environment and is refused under GitHub Actions (tests only). Network is not blocked.
# Always exits 0 once the evidence file is written; the evidence carries PASS/FAIL and every
# command that exited non-zero (#100), not just the last command's status.
set -euo pipefail

spec='' base='' patch='' out='' timeout_s="${OC_VERIFY_TIMEOUT:-300}"
while [ $# -gt 0 ]; do
  case "$1" in
    --spec) spec="$2"; shift 2 ;;
    --base) base="$2"; shift 2 ;;
    --patch) patch="$2"; shift 2 ;;
    --out) out="$2"; shift 2 ;;
    --timeout) timeout_s="$2"; shift 2 ;;
    *) echo "verify: unknown argument $1" >&2; exit 2 ;;
  esac
done
if [ -z "$base" ] || [ -z "$out" ]; then echo "verify: need --base and --out" >&2; exit 2; fi
case "$timeout_s" in '' | *[!0-9-]*) timeout_s=300 ;; esac
mode="${OC_VERIFY_SANDBOX:-user}"
vuser="${OC_VERIFY_USER:-ocverify}"
[[ "$vuser" =~ ^[a-z][a-z0-9-]{1,30}$ ]] || { echo "verify: bad OC_VERIFY_USER" >&2; exit 2; }
case "$mode" in
  user) ;;
  none) if [ "${GITHUB_ACTIONS:-}" = true ]; then echo "verify: OC_VERIFY_SANDBOX=none is for offline tests only" >&2; exit 2; fi ;;
  *) echo "verify: OC_VERIFY_SANDBOX must be user or none" >&2; exit 2 ;;
esac

not_run() { printf 'Verification run by the harness: not run (%s).\n' "$1" >"$out"; echo "verify: not run ($1)"; exit 0; }

if [ -z "$spec" ] || [ ! -s "$spec" ]; then not_run "no approved spec in this run"; fi
block="$(awk '
  /^## Verification[[:space:]]*$/ { inv = 1; next }
  inv && /^## / { exit }
  inv && !open && /^```(bash|sh)[[:space:]]*$/ { open = 1; next }
  open && /^```[[:space:]]*$/ { exit }
  open { print }' "$spec")"
grep -q '[^[:space:]]' <<<"$block" || not_run 'the spec'"'"'s "## Verification" section has no bash block'
[ "$timeout_s" -ge "${OC_VERIFY_MIN_TIMEOUT:-30}" ] || not_run "not enough time left in the job"

block_sha="$(printf '%s\n' "$block" | sha256sum | cut -c1-12)"
base_sha="$(git -C "$base" rev-parse HEAD)"
# Scratch copy under /tmp, never RUNNER_TEMP: that sits in /home/runner (mode 750), which the
# sandbox user can't traverse (live run 41553660354: "cd: ...: Permission denied").
w="$(mktemp -d "${OC_VERIFY_TMPDIR:-/tmp}/oc-verify.XXXXXX")"
log="$(mktemp "${RUNNER_TEMP:-/tmp}/oc-verify-log.XXXXXX")"
cleanup() {
  if [ "$mode" = user ]; then sudo -n pkill -KILL -u "$vuser" 2>/dev/null || true; sudo -n rm -rf "$w"; else rm -rf "$w"; fi
  rm -f "$log"
}
trap cleanup EXIT
mkdir -p "$w/repo" "$w/home"
git -C "$base" archive --format=tar HEAD | tar -xf - -C "$w/repo"
g() { git -C "$w/repo" -c core.hooksPath=/dev/null -c user.name=oc-verify -c user.email=oc-verify@invalid "$@"; }
g init -q
g add -A
g commit -q -m "base ${base_sha:0:12}"
if [ -n "$patch" ] && [ -s "$patch" ]; then
  g apply --index "$patch" 2>/dev/null || not_run "the patch does not apply to ${base_sha:0:12}"
  g commit -q -m "this run's patch"
fi
# Keep the job PATH so actions/setup-python stays visible. Do not reset to
# /usr/bin:/bin: that drops the 3.12 interpreter and falls back to system 3.14.
host_path="${PATH:-/usr/local/bin:/usr/bin:/bin}"
mkdir -p "$w/pybin"
python_line=""
verify_python=""
py_mm=""

python_mm() {
  "$1" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")' 2>/dev/null || echo unknown
}

pick_verify_python() {
  local cand p
  if [ -n "${pythonLocation:-}" ]; then
    for cand in "$pythonLocation/bin/python" "$pythonLocation/bin/python3" "$pythonLocation/python"; do
      if [ -x "$cand" ]; then
        printf '%s\n' "$cand"
        return 0
      fi
    done
  fi
  if p="$(PATH="$host_path" command -v python 2>/dev/null)"; then
    printf '%s\n' "$p"
    return 0
  fi
  for cand in python3.12 python3.13 python3; do
    if p="$(PATH="$host_path" command -v "$cand" 2>/dev/null)"; then
      printf '%s\n' "$p"
      return 0
    fi
  done
  return 1
}

if verify_python="$(pick_verify_python)"; then
  py_mm="$(python_mm "$verify_python")"
  if [ "$py_mm" = 3.12 ] || [ "$py_mm" = 3.13 ]; then
    python_line="Python: python${py_mm} (${verify_python}) from setup-python/PATH."
  else
    python_line="Python: system python3 (${verify_python}, ${py_mm}); no python3.12/3.13 on PATH."
    if [ "$py_mm" = 3.14 ]; then
      python_line="${python_line} WARN: Python 3.14 breaks dbt-core 1.11 (#148); pin setup-python 3.12 in opencode workflows."
    fi
  fi
else
  python_line="Python: python not found on PATH."
fi
if grep -qE '(^|[[:space:]/\"'"'"'])(dbt)([[:space:]]|$)' <<<"$block" && [ -n "$verify_python" ]; then
  if [ "$py_mm" = 3.14 ]; then
    python_line="${python_line} GUARD: Verification runs dbt on Python 3.14 — expect startup crash until workflows pin 3.12."
  fi
fi

# Isolated venv lives in the scratch dir (under /tmp, reachable by the sandbox user).
# Never create .venv inside the adopter working tree. RUNNER_TEMP is often under
# /home/runner (mode 750) and is not traversable by ocverify.
# Dependency caches also stay under /tmp (#372): GitHub-hosted runners start empty,
# so the reusable workflows persist these dirs with setup-uv / actions/cache.
venv="$w/venv"
venv_line=""
deps_line=""
repo="$w/repo"

# Keep caches out of the adopter git tree even if the caller points UV_CACHE_DIR /
# PIP_CACHE_DIR at the workspace. Default paths are world-traversable /tmp dirs so
# the sandbox user can read them if a later step needs to.
cache_under_tmp() {
  local cand="$1" fallback="$2" resolved
  mkdir -p "$fallback"
  if [ -z "$cand" ]; then
    printf '%s\n' "$fallback"
    return 0
  fi
  mkdir -p "$cand" 2>/dev/null || { printf '%s\n' "$fallback"; return 0; }
  resolved="$(cd "$cand" && pwd)"
  case "$resolved" in
    /tmp | /tmp/*) printf '%s\n' "$resolved" ;;
    *) printf '%s\n' "$fallback" ;;
  esac
}

uv_cache="$(cache_under_tmp "${UV_CACHE_DIR:-}" "${OC_VERIFY_TMPDIR:-/tmp}/oc-verify-uv-cache")"
pip_cache="$(cache_under_tmp "${PIP_CACHE_DIR:-}" "${OC_VERIFY_TMPDIR:-/tmp}/oc-verify-pip-cache")"
chmod a+rX "$uv_cache" "$pip_cache" 2>/dev/null || true

# True when the scratch repo or the adopter checkout would receive cache writes.
cache_in_worktree() {
  local cand="$1" root resolved
  for root in "$repo" "$base"; do
    [ -n "$root" ] && [ -d "$root" ] || continue
    resolved="$(cd "$root" && pwd)"
    case "$cand" in
      "$resolved" | "$resolved"/*) return 0 ;;
    esac
  done
  return 1
}
if cache_in_worktree "$uv_cache"; then
  uv_cache="${OC_VERIFY_TMPDIR:-/tmp}/oc-verify-uv-cache"
  mkdir -p "$uv_cache"
fi
if cache_in_worktree "$pip_cache"; then
  pip_cache="${OC_VERIFY_TMPDIR:-/tmp}/oc-verify-pip-cache"
  mkdir -p "$pip_cache"
fi

installer="pip"
have_uv=0
if command -v uv >/dev/null 2>&1; then have_uv=1; fi

pip_install() {
  PIP_CACHE_DIR="$pip_cache" PIP_DISABLE_PIP_VERSION_CHECK=1 \
    "$venv/bin/python" -m pip install -q --disable-pip-version-check "$@"
}

uv_install() {
  UV_CACHE_DIR="$uv_cache" UV_NO_PROGRESS=1 \
    uv pip install --python "$venv/bin/python" -q "$@"
}

pkg_install() {
  if [ "$installer" = uv ]; then
    uv_install "$@" && return 0
    # uv failed this spec; seed pip into the uv venv and retry with the pip cache.
    uv_install pip >/dev/null 2>&1 || true
    if [ -x "$venv/bin/pip" ] || "$venv/bin/python" -m pip --version >/dev/null 2>&1; then
      installer="pip"
      pip_install "$@" && return 0
    fi
    return 1
  fi
  pip_install "$@"
}

pyproject_extras() {
  "$venv/bin/python" - "$repo/pyproject.toml" <<'PY'
import sys
from pathlib import Path
try:
    import tomllib
except ImportError:
    tomllib = None
path = Path(sys.argv[1])
extras = []
if tomllib is not None:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    opt = (data.get("project") or {}).get("optional-dependencies") or {}
    for name in ("dev", "test", "tests"):
        if name in opt:
            extras.append(name)
print(",".join(extras))
PY
}

install_adopter_deps() {
  if [ -f "$repo/requirements.txt" ]; then pkg_install -r "$repo/requirements.txt" || true; fi
  if [ -f "$repo/requirements-dev.txt" ]; then pkg_install -r "$repo/requirements-dev.txt" || true; fi
  if [ -f "$repo/requirements-test.txt" ]; then pkg_install -r "$repo/requirements-test.txt" || true; fi
  if [ -f "$repo/pyproject.toml" ]; then
    extras="$(pyproject_extras)"
    if [ -n "$extras" ]; then
      pkg_install -e "$repo/.[${extras}]" || pkg_install -e "$repo" || true
    else
      pkg_install -e "$repo" || true
    fi
  fi
  if grep -qE '(^|[[:space:]/])pytest([[:space:]]|$)|python([0-9.]*)?[[:space:]]+-m[[:space:]]+pytest' <<<"$block"; then
    if ! "$venv/bin/python" -c "import pytest" >/dev/null 2>&1; then
      pkg_install pytest || true
    fi
  fi
}

create_venv() {
  if [ "$have_uv" = 1 ]; then
    if UV_CACHE_DIR="$uv_cache" uv venv --python "$verify_python" "$venv" >"$w/venv.err" 2>&1; then
      installer="uv"
      return 0
    fi
  fi
  installer="pip"
  rm -rf "$venv"
  "$verify_python" -m venv "$venv" >"$w/venv.err" 2>&1
}

if [ -n "$verify_python" ]; then
  deps_start=$SECONDS
  if create_venv; then
    install_adopter_deps
    chmod -R a+rX "$uv_cache" "$pip_cache" 2>/dev/null || true
    deps_s=$((SECONDS - deps_start))
    cache_note="$pip_cache"
    [ "$installer" = uv ] && cache_note="$uv_cache"
    # Put the venv bin dir first. A pybin symlink to the venv interpreter can
    # skip pyvenv.cfg and fall back to system site-packages (no pytest).
    verify_python="$venv/bin/python"
    venv_line="Venv: ${venv} (adopter deps installed when present; working tree untouched)."
    deps_line="Deps: ${deps_s}s via ${installer}; cache ${cache_note}."
    echo "verify: venv+deps ${deps_s}s via ${installer} (cache ${cache_note})"
    verify_path="$venv/bin:$host_path"
  else
    ln -sf "$verify_python" "$w/pybin/python3"
    ln -sf "$verify_python" "$w/pybin/python"
    venv_line="Venv: not created ($(tr '\n' ' ' <"$w/venv.err" | head -c 200))."
    verify_path="$w/pybin:$host_path"
  fi
else
  verify_path="$w/pybin:$host_path"
fi
# #100: judge EVERY command, not just the last one. The wrapper keeps the block in one shell (cd and
# variables carry over) and runs all of it, but an ERR trap records each command that exits
# non-zero (line, status, command) in status.txt; pipefail makes a failing stage of a pipeline
# count. set -e stops the block after the first failure (#148: no \"passed\" line after a crash).
# Commands tested by if/while/&&/|| are not failures (normal bash ERR rules).
# Line 1 of verify.sh is this quiet preamble (stderr, so its xtrace, goes nowhere); the block
# starts on line 2, hence LINENO-1. xtrace is turned on at the end of the preamble.
{
  # shellcheck disable=SC2016 # expanded by the sandboxed bash, on purpose
  printf '%s\n' '{ __oc_status="$1"; __oc_err() { printf "line %s: exit %s: %s\n" "$(($2 - 1))" "$1" "$3" >>"$__oc_status"; }; set -Ee -o pipefail; trap '"'"'{ __oc_err "$?" "$LINENO" "$BASH_COMMAND"; } 2>/dev/null'"'"' ERR; set -x; } 2>/dev/null'
  printf '%s\n' "$block"
} >"$w/verify.sh"
: >"$w/status.txt"

clean_env=(env -i "PATH=$verify_path" "HOME=$w/home" "LANG=C.UTF-8" "TERM=dumb" "CI=true")
# shellcheck disable=SC2016 # $1..$3 are expanded by the inner bash, on purpose
run_cmd=(bash -c 'cd "$1" && exec timeout -k 10 "$2" bash "$3" "$4"' verify "$w/repo" "$timeout_s" "$w/verify.sh" "$w/status.txt")
if [ "$mode" = user ]; then
  id -u "$vuser" >/dev/null 2>&1 || sudo -n useradd --system --no-create-home --shell /bin/bash "$vuser"
  sudo -n chown -R "$vuser:" "$w"
  sudo -n -u "$vuser" -- test -x "$w/repo" -a -w "$w/home" \
    || not_run "the sandbox user ${vuser} cannot reach the scratch copy under $(dirname "$w")"
  runner=(sudo -n -u "$vuser" -- "${clean_env[@]}" "${run_cmd[@]}")
  sandbox="separate unprivileged user ${vuser}, empty environment (no tokens or keys)"
else
  runner=("${clean_env[@]}" "${run_cmd[@]}")
  sandbox="current user, empty environment (offline test mode)"
fi

start=$SECONDS
set +e
"${runner[@]}" </dev/null >"$log" 2>&1
rc=$?
set -e
dur=$((SECONDS - start))
# status.txt sits in the scratch copy, which belongs to the sandbox user in "user" mode (mode 700),
# so read it as that user. Unreadable -> FAIL, never a silent PASS (#108: live run 41769227853
# reported PASS while the block's test exited 1).
status_ok=yes
if [ "$mode" = user ]; then
  failed_cmds="$(sudo -n -u "$vuser" -- cat "$w/status.txt" 2>/dev/null)" || status_ok=no
else
  failed_cmds="$(cat "$w/status.txt" 2>/dev/null)" || status_ok=no
fi
failed_cmds="$(head -c 4000 <<<"$failed_cmds")"
nfail="$(grep -c . <<<"$failed_cmds" || true)"
case "$rc" in
  124 | 137) status="FAIL: timed out after ${timeout_s}s" ;;
  *)
    if [ "$status_ok" = no ]; then status="FAIL: could not read the per-command status (block exit ${rc})"
    elif [ "$nfail" -gt 0 ]; then status="FAIL: ${nfail} command(s) exited non-zero (block exit ${rc})"
    elif [ "$rc" -ne 0 ]; then status="FAIL: block exited ${rc}"
    else status="PASS: every command exited 0"
    fi
    ;;
esac

{
  echo "Verification run by the harness (scripts/opencode-verify.sh), not by the model."
  echo "Commands: the bash block under \"## Verification\" in the approved spec (sha256 ${block_sha})."
  echo "Tree: ${base_sha:0:12} plus this run's patch, committed in a scratch copy (HEAD~1 is the base; no origin remote)."
  echo "Sandbox: ${sandbox}; network not blocked; ${timeout_s}s limit."
  if [ -n "$python_line" ]; then echo "$python_line"; fi
  if [ -n "$venv_line" ]; then echo "$venv_line"; fi
  if [ -n "$deps_line" ]; then echo "$deps_line"; fi
  echo "Result: ${status}; ${dur}s. Each \"+ \" line is a command as run; read the outputs below it."
  echo "Per-command status: every command ran; any that exited non-zero is listed here (line in the block, exit code, command)."
  if [ "$nfail" -gt 0 ]; then printf '%s\n' "$failed_cmds" | sed 's/^/  FAILED /'; else echo "  (none failed)"; fi
  echo "--- output ---"
  cat "$log"
} >"$out"
echo "verify: ${status} (${dur}s); evidence in $(basename "$out")"
