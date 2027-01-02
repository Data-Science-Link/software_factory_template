# predict-expect: model=Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo cost=0.1780 rule=1
---
spec_version: 1
issue: 9008
title: Pre-filled Flash, no override reason, re-routed
status: draft
complexity: complex
complexity_reason: fixture
risk: normal
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: copied from spec template default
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
