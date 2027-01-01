---
spec_version: 1
issue: 91
title: Run-start spec that sets its own retry keys
status: approved
complexity: standard
complexity_reason: fixture
risk: normal
work_type: code
retry: true
escalated_from: deepseek-ai/DeepSeek-V4-Flash-0731
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_override_reason:
model_reason: fixture default
predicted_tokens_in: 300000
predicted_tokens_cached: 240000
predicted_tokens_out: 20000
predicted_cost_usd: 0.0108
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: grok-bot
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
