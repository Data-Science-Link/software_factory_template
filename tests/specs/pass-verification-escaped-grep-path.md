<!-- factory-spec v1 -->
---
spec_version: 1
issue: 1
title: Escaped-dot grep references an existing path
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
drafted_by: oc-spec-run
---

## Goal
README should mention the factory doc.

## Files
- Read: `README.md`

## Acceptance Criteria
- [ ] FACTORY.md is mentioned in README.

## Verification
```bash
grep -q "\.factory/FACTORY\.md" README.md
```
Expected: README references the factory doc.

## Out of Scope
Nothing else.