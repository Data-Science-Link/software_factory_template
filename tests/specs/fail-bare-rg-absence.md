# spec-check-expect: bare rg
---
spec_version: 1
issue: 364
title: Bare rg absence check
status: draft
complexity: simple
complexity_reason: fixture
risk: trivial
work_type: code
model:
model_override_reason:
model_reason:
predicted_tokens_in: 0
predicted_tokens_cached: 0
predicted_tokens_out: 0
predicted_cost_usd: 0
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: null
approved_at: null
drafted_by: grok-bot
---
## Goal
A Verification block that expects no matches.

## Files
- Read: `README.md`

## Acceptance Criteria
- [ ] The old string is gone.

## Verification
```bash
rg 'OLD_FACTORY_STRING' README.md
```
Expected: no matches.

## Out of Scope
Nothing else.
