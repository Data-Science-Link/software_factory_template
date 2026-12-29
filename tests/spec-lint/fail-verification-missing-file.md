---
issue: 1
title: Verification names a missing file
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
- [ ] README still exists.

## Bad inputs and edge cases
- Empty input → exit 1.

## Verification
```bash
cat does-not-exist-364.md
```
Expected: the file contents.
