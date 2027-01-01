# predict-expect: model=deepseek-ai/DeepSeek-V4-Pro-0813 cost=0.1540 rule=2
---
spec_version: 1
issue: 9005
title: Spec run routing (high risk)
status: draft
complexity: simple
complexity_reason: fixture
risk: high
work_type: spec
model:
model_reason:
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
