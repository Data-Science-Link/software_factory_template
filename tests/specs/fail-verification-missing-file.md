# spec-check-expect: not in the repo or the ## Files list
---
spec_version: 1
issue: 1
title: Verification names a missing file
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
Short context for the change.

## Files
- Read: `README.md`

## Acceptance Criteria
- [ ] README still exists.

## Verification
```bash
cat does-not-exist-364.md
```
Expected: the file contents.

## Out of Scope
Nothing else.
