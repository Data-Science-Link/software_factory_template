# spec-check-expect: absolute cd
<!-- factory-spec v1 -->
---
spec_version: 1
issue: 99
title: Absolute cd in verification
status: draft
complexity: simple
complexity_reason: test
risk: trivial
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: test
predicted_tokens_in: 1000
predicted_tokens_cached: 800
predicted_tokens_out: 100
predicted_cost_usd: 0.001
budget_cap_usd: 1.00
price_table_version: 2026-11-01
approved_by: null
approved_at: null
drafted_by: test
---
## Goal
x

## Files
- Create: `scripts/example.py`

## Acceptance Criteria
x

## Verification
```bash
cd /home/runner/work/org/repo
python3 -c "print(1)"
```
Expected: 1

## Out of Scope
none
