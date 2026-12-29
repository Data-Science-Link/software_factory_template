#!/usr/bin/env bash
# Offline tests for opencode-session-export.py (input_hash merge on sanitized exports).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
passed=0; failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

if "$py" - "$root/scripts/opencode-session-export.py" <<'PY'
import importlib.util, json, sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("ose", sys.argv[1])
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

raw = json.loads((Path("tests/opencode-session-export/raw.json")).read_text(encoding="utf-8"))
san = json.loads((Path("tests/opencode-session-export/san.json")).read_text(encoding="utf-8"))
expected = {"prt_one": mod.short_input_hash({"filePath": "a.py"}),
            "prt_two": mod.short_input_hash({"filePath": "b.py"})}
got = mod.tool_input_hashes(raw)
assert got == expected, (got, expected)
mod.merge_input_hashes(san, got)
h1 = san["messages"][0]["parts"][1]["state"]["input_hash"]
h2 = san["messages"][0]["parts"][2]["state"]["input_hash"]
assert h1 != h2, san
assert h1 == expected["prt_one"]
print("ok")
PY
then ok "merge input_hash into redacted sanitized export"
else bad "merge input_hash into redacted sanitized export"; fi

echo "Results: $passed passed, $failed failed"
[ "$failed" -eq 0 ]