<!-- factory-spec v1 -->
---
spec_version: 1
issue: 382
title: 'Fixture: verification fails on main'
status: draft
complexity: simple
complexity_reason: harness fixture
risk: trivial
work_type: code
model:
model_override_reason:
model_reason:
predicted_tokens_in:
predicted_tokens_cached:
predicted_tokens_out:
predicted_cost_usd:
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: null
approved_at: null
drafted_by: oc-spec-run
---

## Outcome
Harness fixture only.

## Context
#382 verify-on-main acceptance case.

## Scope
No product change.

## Out of scope
Everything.

## Files
- Read: `AGENTS.md`

## Acceptance criteria
- [ ] Verification fails on main with an assertion.

## Bad inputs and edge cases
- Fixture only; not used in production runs.

## Verification
```bash
grep -q 'ZZZ_ISSUE_382_VERIFY_SENTINEL' AGENTS.md
```
Expected: grep fails on main until the build adds the sentinel.

## Classification
Simple, trivial.

## Cost forecast
None.

## Manual steps for Michael
None.

## Dependencies
None.

## Worker prompt
Fixture; do not use in production runs.