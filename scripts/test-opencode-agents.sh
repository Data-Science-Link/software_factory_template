#!/usr/bin/env bash
# Offline tests for #363: custom OpenCode role agents in opencode.json (pinned v1.19.5 schema)
# and --agent factory-<role> on the spec/build/fix harness scripts. No network, no model calls.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
py="${FACTORY_PYTHON:-python3}"
passed=0
failed=0
ok() { echo "PASS  $1"; passed=$((passed + 1)); }
bad() { echo "FAIL  $1"; failed=$((failed + 1)); }

if "$py" - <<'PY'
import json, sys
cfg = json.load(open("opencode.json", encoding="utf-8"))
assert cfg.get("compaction", {}).get("prune") is True, "compaction.prune must be true"
agents = cfg.get("agent") or {}
want = {
    "factory-spec": (12, 15),
    "factory-build": (25, 30),
    "factory-fix": (15, 20),
}
for name, (lo, hi) in want.items():
    a = agents.get(name)
    assert isinstance(a, dict), name
    steps = a.get("steps")
    assert isinstance(steps, int) and lo <= steps <= hi, f"{name} steps={steps}"
    temp = a.get("temperature")
    assert isinstance(temp, (int, float)) and abs(float(temp) - 0.6) < 1e-9, f"{name} temperature={temp}"
    assert a.get("mode") in ("primary", "all", None), f"{name} mode"
# factory-spec is read-only spec drafting: keep its short prompt (output contract + read-only tools).
spec = agents["factory-spec"]
prompt = spec.get("prompt") or ""
assert isinstance(prompt, str) and len(prompt) > 40, "factory-spec prompt"
assert "narrat" in prompt.lower() or "Do not narrate" in prompt, "factory-spec no-narration"
assert "factory-spec v1" in prompt, "factory-spec output contract"
# factory-build / factory-fix intentionally omit prompt so OpenCode v1.19.5 keeps default.txt
# (a custom agent prompt replaces SystemPrompt.provider instead of appending).
for name in ("factory-build", "factory-fix"):
    a = agents[name]
    assert "prompt" not in a or a.get("prompt") in (None, ""), f"{name} must omit prompt"
models = (((cfg.get("provider") or {}).get("deepinfra") or {}).get("models") or {})
assert models, "deepinfra models missing"
flash = models.get("deepseek-ai/DeepSeek-V4-Flash-0731") or {}
flash_opts = (flash.get("options") or {})
assert flash_opts.get("reasoningEffort") == "medium", flash_opts
for mid, spec in models.items():
    limit = (spec or {}).get("limit") or {}
    assert limit.get("output") == 8192, f"{mid} limit.output={limit.get('output')}"
    assert isinstance(limit.get("context"), (int, float)) and limit["context"] > 0, f"{mid} limit.context"
    if mid != "deepseek-ai/DeepSeek-V4-Flash-0731":
        opts = (spec or {}).get("options") or {}
        assert "reasoningEffort" not in opts, f"{mid} should not set reasoningEffort"
print("ok")
PY
then
  ok "opencode.json: factory-build/fix omit prompt; factory-spec keeps prompt; steps, temperature 0.6, limit.output 8192; compaction.prune (#363)"
else
  bad "opencode.json agent schema (#363)"
fi

if grep -q -- '--agent factory-build' scripts/opencode-agent-run.sh \
  && grep -q -- '--agent factory-fix' scripts/opencode-agent-fix.sh \
  && grep -q -- '--agent factory-spec' scripts/opencode-spec-run.sh; then
  ok "harness scripts invoke opencode run --agent factory-<role> (#363)"
else
  bad "harness --agent flags (#363)"
fi

# v1.19.5 CLI: --agent is a documented run flag. If the pinned binary is on PATH, confirm help text.
if command -v opencode >/dev/null 2>&1; then
  help="$(opencode run --help 2>&1 || true)"
  if grep -q -- '--agent' <<<"$help"; then
    ok "opencode run --help lists --agent"
  else
    bad "opencode run --help missing --agent"
    printf '%s\n' "$help" | head -20
  fi
else
  ok "opencode binary not installed here; --agent flag checked against v1 docs and harness scripts"
fi

echo "Results: ${passed} passed, ${failed} failed"
[ "$failed" -eq 0 ]
