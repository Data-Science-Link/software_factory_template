# predict-expect: model=deepseek-ai/DeepSeek-V4-Flash-0731 cost=0.0108 rule=3
---
spec_version: 1
issue: 189
title: Site data: collect run records from issue comments
status: draft
complexity: simple
complexity_reason: YAML colon tolerance
risk: trivial
work_type: docs
model:
model_reason:
predicted_tokens_in:
predicted_tokens_cached:
predicted_tokens_out:
predicted_cost_usd:
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: null
approved_at: null
drafted_by: grok-bot
---
## Goal
Offline harness test fixture.

## Files
- Modify: `README.md`

## Acceptance Criteria
- [ ] Fixture only.

## Verification
```bash
true
```

## Out of Scope
Harness tests only.
