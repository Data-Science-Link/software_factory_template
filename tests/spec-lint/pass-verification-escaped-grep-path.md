---
issue: 1
title: Escaped-dot grep references an existing path
risk: trivial
complexity: simple
---
## Context
Short context for the change.

## Out of scope
Nothing else.

## Files
- Read: `README.md`

## Acceptance criteria
- [ ] FACTORY.md is mentioned in README.

## Bad inputs and edge cases
- Missing file → grep fails.

## Verification
```bash
grep -q "\.factory/FACTORY\.md" README.md
```
Expected: README references the factory doc.