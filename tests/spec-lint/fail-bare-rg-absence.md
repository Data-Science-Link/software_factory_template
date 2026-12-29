---
issue: 364
title: Bare rg absence check
risk: trivial
complexity: simple
---
## Context
A Verification block that expects no matches.

## Out of scope
Nothing else.

## Files
- Read: `README.md`

## Acceptance criteria
- [ ] The old string is gone.

## Bad inputs and edge cases
- Missing README → fail.

## Verification
```bash
rg 'OLD_FACTORY_STRING' README.md
```
Expected: no matches.
