---
issue: 364
title: Handled rg absence check
risk: trivial
complexity: simple
---
## Context
Absence is asserted with a handled rg exit code.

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
! rg 'OLD_FACTORY_STRING' README.md
rg 'OLD_FACTORY_STRING' README.md || true
```
Expected: no matches.
