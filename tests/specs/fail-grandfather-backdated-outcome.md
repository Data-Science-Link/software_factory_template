# spec-check-expect: spec must have exactly 5 sections in order
<!-- factory-spec v1 -->
---
spec_version: 1
issue: 58
title: Fake legacy via backdated approved_at (not under factory/specs)
status: approved
complexity: standard
complexity_reason: test fixture
risk: normal
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: test
predicted_tokens_in: 1000
predicted_tokens_cached: 800
predicted_tokens_out: 100
predicted_cost_usd: 0.001
budget_cap_usd: 1.00
price_table_version: 2026-11-01
approved_by: michael
approved_at: '2026-11-02T12:00:00Z'
drafted_by: grok-bot
---
## Outcome
Forged legacy layout.

## Context
x

## Scope
x

## Files
- Create: `factory/x/ok.md`

## Acceptance criteria
- [ ] x

## Verification
```bash
true
```
Expected: ok

## Out of Scope
x