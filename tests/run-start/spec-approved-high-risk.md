---
spec_version: 1
issue: 91
title: Run-start approved high-risk fixture
status: approved
complexity: standard
complexity_reason: fixture
risk: high
work_type: code
model: deepseek-ai/DeepSeek-V4-Pro-0813
model_override_reason:
model_reason: fixture default
predicted_tokens_in: 1000000
predicted_tokens_cached: 800000
predicted_tokens_out: 50000
predicted_cost_usd: 0.4700
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: michael
over_target_approved_by: michael
approved_at: 2026-11-02T12:00:00Z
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
