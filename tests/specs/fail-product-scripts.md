# spec-check-expect: workers must not list scripts/
# spec-check-mode: product
# spec-check-mode: template
---
spec_version: 1
issue: 163
title: Product mode scripts path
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
x

## Files
- Create: `scripts/foo.sh`

## Acceptance Criteria
x

## Verification
```bash
true
```

## Out of Scope
None.
