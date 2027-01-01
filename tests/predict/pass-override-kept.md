# predict-expect: model=deepseek-ai/DeepSeek-V4-Flash-0731 cost=0.0318
---
spec_version: 1
issue: 9009
title: Owner override with reason is kept
status: draft
complexity: complex
complexity_reason: fixture
risk: normal
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: 
model_override_reason: Michael asked for Flash on this complex issue
predicted_tokens_in: 0
predicted_tokens_cached: 0
predicted_tokens_out: 0
predicted_cost_usd: 0
budget_cap_usd: 1.00
price_table_version: ""
approved_by: null
approved_at: null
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
