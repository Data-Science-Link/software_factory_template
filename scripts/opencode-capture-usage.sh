#!/usr/bin/env bash
# Plain-markdown token usage from sanitized opencode session exports (scripts/factory-usage.py).
set -euo pipefail

out="${1:-}"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
art="${OC_ARTIFACT_DIR:-}"
rec="${OC_RECORD_DIR:-${art%/}-record}"
session_dir="${OC_USAGE_SESSION_DIR:-$rec/usage}"

body=""
cost_var=""

body_and_cost="$(python3 - "$here" "$session_dir" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

here, session_dir = sys.argv[1], Path(sys.argv[2])
usage_py = Path(here) / "factory-usage.py"

def fmt_tokens(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1000:
        s = f"{n / 1000:.1f}"
        if s.endswith(".0"):
            return f"{int(n / 1000)}.0K"
        return f"{s}K"
    return str(n)

def fmt_cost(v) -> str:
    if v is None:
        return "not measured"
    s = f"${float(v):.6f}".rstrip("0").rstrip(".")
    return s

paths = []
fixture = os.environ.get("OPENCODE_USAGE_FIXTURE", "").strip()
if fixture:
    paths = [p for p in fixture.split(":") if p]
else:
  paths = sorted(session_dir.glob("session-*.json")) if session_dir.is_dir() else []
  paths = [str(p) for p in paths]

if not paths:
    print(json.dumps({"body": "", "cost": None, "empty": True}))
    raise SystemExit(0)

proc = subprocess.run(
    [sys.executable, str(usage_py), *paths],
    capture_output=True,
    text=True,
)
if proc.returncode != 0:
    print(json.dumps({"body": "", "cost": None, "empty": True}))
    raise SystemExit(0)

data = json.loads(proc.stdout)
models = data.get("models") or []
model = models[0] if len(models) == 1 else (", ".join(models) if models else "unknown (not in export)")
tokens_in = int(data.get("tokens_in") or 0)
tokens_cached = int(data.get("tokens_cached") or 0)
tokens_out = int(data.get("tokens_out") or 0)
uncached_in = max(0, tokens_in - tokens_cached)
cost = data.get("opencode_cost_usd")

if uncached_in == 0 and tokens_out == 0:
    print(json.dumps({"body": "", "cost": None, "empty": True}))
    raise SystemExit(0)

cost_display = "not measured" if cost is None else fmt_cost(cost)
lines = [
    "## Token usage (opencode export)",
    "",
    f"- Model: {model}",
    f"- Input tokens: {fmt_tokens(uncached_in)}",
    f"- Output tokens: {fmt_tokens(tokens_out)}",
    f"- Cache read: {fmt_tokens(tokens_cached)}",
    f"- OpenCode-reported cost: {cost_display}",
    "- Source: `opencode session export --sanitize` (via run meter)",
]
print(json.dumps({"body": "\n".join(lines), "cost": cost, "empty": False}))
PY
)"

if python3 -c 'import json,sys; d=json.loads(sys.argv[1]); sys.exit(0 if d.get("empty") else 1)' "$body_and_cost" 2>/dev/null; then
  body="## Token usage (opencode export)

(not available — no sanitized session exports in the run record yet)"
else
  body="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["body"])' "$body_and_cost")"
  cost_var="$(python3 -c 'import json,sys; c=json.loads(sys.argv[1]).get("cost"); print(f"OC_OPENCODE_COST=${c}" if c is not None else "", end="")' "$body_and_cost")"
fi

if [ -n "$out" ]; then
  printf '%s\n' "$body" >"$out"
fi
printf '%s\n' "$body"
if [ -n "$cost_var" ]; then
  printf '%s\n' "$cost_var"
fi