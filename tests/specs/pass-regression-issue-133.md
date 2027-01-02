<!-- factory-spec v1 -->
---
spec_version: 1
issue: 133
title: '#30 part 1: factory-usage.py parser + tests on a real OpenCode usage fixture'
status: approved
complexity: standard
complexity_reason: one new parser and one new test script over real fixtures; strict
  validation rules but no orchestration, network or PR edits
risk: high
work_type: code
model: Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo
model_override_reason: 
model_reason: 'High risk or complex work (build/fix) → Qwen3-Coder, fast non-thinking coder (issue 128)'
predicted_tokens_in: 1000000
predicted_tokens_cached: 800000
predicted_tokens_out: 50000
predicted_cost_usd: 0.1900
budget_cap_usd: 1.00
price_table_version: '2026-11-02'
approved_by: michael
approved_at: '2026-11-07T10:42:00-06:00'
drafted_by: grok-bot
---
## Goal
`scripts/factory-usage.py` turns one or more `opencode export <sessionID> --sanitize` JSON files into a single key-sorted JSON object of run totals (tokens, cached tokens, requests, OpenCode's cost). It counts each request exactly once and fails loudly on missing or unknown usage fields. `scripts/test-factory-usage.sh` proves this against the real OpenCode 1.19.5 fixtures in `tests/factory-usage/`.

## Files
- Create: `scripts/factory-usage.py`, `scripts/test-factory-usage.sh`.
- Read first: `tests/factory-usage/README.md`, `tests/factory-usage/opencode-export-session-1.json`, `tests/factory-usage/opencode-export-session-2.json`, `scripts/factory-validate-run.py` (`cost_from_usage`), `.factory/schemas/run-record.schema.json`, `scripts/test-run-start.sh` (test style).

## Acceptance Criteria
- [ ] Both real fixtures (in either argument order) print exactly `{"models": ["deepinfra/Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo"], "opencode_cost_usd": 0.00164, "requests": 4, "sessions": 2, "source": "opencode-export", "tokens_cached": 8000, "tokens_in": 10000, "tokens_out": 240, "tokens_reasoning": 0}`.
- [ ] Session 1 alone gives `tokens_in` 3500, `tokens_cached` 2800, `tokens_out` 90, `requests` 2, `opencode_cost_usd` 0.00058.
- [ ] Multi-session fixture sums all sessions (tokens and requests); passing the same file twice exits 3 (duplicate session), so nothing is counted twice.
- [ ] Cached tokens are read: `cost_from_usage(10000, 8000, 240, 0.30, 0.10, 1.00)`, imported from `scripts/factory-validate-run.py` via `importlib`, equals 0.00164 within 1e-9, which matches OpenCode's own cost.
- [ ] One assistant message with its `cost` removed → `opencode_cost_usd` is `null` and the tokens are unchanged (never a partial cost).
- [ ] Bad inputs each exit 3 with empty stdout: unparseable JSON; the `opencode-stats-models.txt` text file; an unknown key added to a message's `tokens`; `cache.read` removed; an assistant message with no `tokens`; a session `info.tokens.input` that doesn't match its messages; an export with no assistant messages.
- [ ] No arguments and no `OPENCODE_USAGE_FIXTURE` → exit 2; a missing path → exit 2; the `OPENCODE_USAGE_FIXTURE` override gives the same output as positional arguments.
- [ ] No key or token printed: with a sentinel env var set (for example `FACTORY_TEST_SECRET=sentinel-value`), the sentinel appears in neither stdout nor stderr of any case.

## Verification
```bash
bash scripts/test-factory-usage.sh
python3 scripts/factory-usage.py tests/factory-usage/opencode-export-session-1.json tests/factory-usage/opencode-export-session-2.json
git diff --name-only HEAD~1 | sort
```

Expected: every `test-factory-usage.sh` line `PASS` and a final `Results: <n> passed, 0 failed`; the second command prints the exact JSON line in the first acceptance criterion; the changed-file list is only `factory/specs/issue-133.md`, `scripts/factory-usage.py`, `scripts/test-factory-usage.sh`.

## Out of Scope
- Run records, key-spend cross-check, `factory-run-end.sh` (#134); PR-body rewrite (#135); workflow wiring (#31).
- Recovering the title-generation calls that OpenCode does not record (see the README caveat); #134's key-spend cross-check covers that gap.
- Any edit to existing files, including the fixtures and README in `tests/factory-usage/`, `.github/`, `opencode.json`, `.factory/`, and `requirements-factory.txt`.
- `factory/specs/issue-133.md`: the harness writes it.
