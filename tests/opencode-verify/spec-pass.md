<!-- factory-spec v1 -->
---
spec_version: 1
issue: 7
title: Harness verification fixture (spec-pass)
status: approved
complexity: simple
complexity_reason: offline harness verify tests only
risk: normal
work_type: docs
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_override_reason:
model_reason: fixture default
predicted_tokens_in: 1000
predicted_tokens_cached: 800
predicted_tokens_out: 100
predicted_cost_usd: 0.001
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: grok-bot
approved_at: 2026-11-02T12:00:00Z
drafted_by: grok-bot
---

## Goal
`factory/x/hello.md` exists for offline `scripts/opencode-verify.sh` tests (fixture only).

## Files
- Read: `factory/x/hello.md`

## Acceptance Criteria
- [ ] Harness verification runs the bash block without touching secrets.

## Verification
```bash
cat factory/x/hello.md
echo "key=${DEEPINFRA_API_KEY:-unset} gh=${GH_TOKEN:-unset}"
git diff --name-only HEAD~1
```
Expected: harness-only.

## Out of Scope
Everything else.