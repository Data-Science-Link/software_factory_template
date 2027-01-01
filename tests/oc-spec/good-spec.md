<!-- factory-spec v1 -->
---
spec_version: 1
issue: 7
title: 'Add a hello doc'
status: approved
complexity: standard
complexity_reason: one new doc plus a test fixture
risk: normal
work_type: docs
model: deepseek-ai/DeepSeek-V4-Pro-0813
model_override_reason: the worker should not set this
model_reason: worker guess
predicted_tokens_in: 0
predicted_tokens_cached: 0
predicted_tokens_out: 0
predicted_cost_usd: 0
budget_cap_usd: 1.00
price_table_version: ''
approved_by: michael
approved_at: '2026-11-02T12:00:00Z'
drafted_by: grok-bot
---

## Goal
`factory/x/hello.md` exists and says hello. Issue #7 asks for a hello doc.

## Files
- Create: `factory/x/hello.md`

## Acceptance Criteria
- [ ] The file exists with one line `hello`.

## Verification
```bash
cat factory/x/hello.md
```
Expected: `hello`.

## Out of Scope
Anything else.