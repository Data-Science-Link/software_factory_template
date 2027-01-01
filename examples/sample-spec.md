---
spec_version: 1
issue: 1
title: "Expose app greeting helper"
status: approved
complexity: simple
complexity_reason: small product helper
risk: trivial
work_type: code
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_reason: routed
predicted_tokens_in: 10000
predicted_tokens_cached: 8000
predicted_tokens_out: 1000
predicted_cost_usd: 0.01
budget_cap_usd: 1.00
price_table_version: 2026-11-02
approved_by: grok-bot
approved_at: '2026-11-02T12:00:00Z'
drafted_by: grok-bot
---
## Goal

Add a small `greet(name)` helper in the product app and cover it with a unit test.

## Files

- Modify: `src/app.py` (add `greet` and wire the CLI entry)
- Modify: `tests/test_app.py` (assert greeting output for a sample name)

## Acceptance Criteria

- [ ] `greet` returns the sample greeting.
- [ ] Empty or whitespace-only names return a fixed placeholder string.

## Verification

```bash
set -euo pipefail
python3 -m pytest tests/test_app.py -q
```

## Out of Scope

Do not change unrelated product files.