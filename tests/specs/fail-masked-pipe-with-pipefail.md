# spec-check-expect: head/tail/sed/grep/awk
---
spec_version: 1
issue: 148
title: Pipe with pipefail still masks via head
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
- Read: `README.md`

## Acceptance Criteria
x

## Verification
```bash
set -o pipefail
bash scripts/test-example.sh | head -20
```

## Out of Scope
None.
