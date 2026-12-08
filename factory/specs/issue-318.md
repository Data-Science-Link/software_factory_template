<!-- factory-spec v1 -->
---
spec_version: 1
issue: 318
title: 'Docs: TROUBLESHOOTING note on inference-only DEEPINFRA_API_KEY'
status: approved
complexity: simple
complexity_reason: 'one sentence added to one docs file'
risk: trivial
work_type: docs
model: deepseek-ai/DeepSeek-V4-Flash-0731
model_override_reason: 
model_reason: 'Default for all other factory worker runs → V4 Flash'
predicted_tokens_in: 300000
predicted_tokens_cached: 240000
predicted_tokens_out: 20000
predicted_cost_usd: 0.0108
budget_cap_usd: 1.00
price_table_version: '2026-11-02'
approved_by: grok-bot
approved_at: '2026-12-07T18:30:02-06:00'
drafted_by: oc-spec-run
---

## Outcome

`docs/TROUBLESHOOTING.md` gains one sentence stating that the Actions secret `DEEPINFRA_API_KEY` must be an inference-only key with a spend limit and must not have the agents scope; nothing else changes.

## Context

Issue #318. After rotating the Actions DeepInfra key, a smoke test ran fine; the one requested real change is a docs fix. The Actions workers use the repo secret `DEEPINFRA_API_KEY` (see `docs/SETUP.md`, "DeepInfra key (secret + variable)"). To keep spend guarded, that key must be scoped inference-only with a spend limit and must not carry the agents scope. `docs/TROUBLESHOOTING.md` currently documents several DeepInfra/agent symptom tables but has no note about the key's required scope. The owner guidance confirms the only change is one sentence to that file.

## Scope

Add one sentence to `docs/TROUBLESHOOTING.md` stating that the Actions secret `DEEPINFRA_API_KEY` must be an inference-only key with a spend limit and must not have the agents scope. Place it where it is clearly visible to operators, for example in the setup-related note near the top of the file or as a short line under an existing relevant heading. Do not change workflows, scripts, or any other file.

## Out of scope

Do not change any workflow, any script under `scripts/` (protected or otherwise), `.github/`, `opencode.json`, any `AGENTS.md`, any dot-path or owner-only `.factory/` file, `requirements-factory.txt`, or any other file. Do not alter other content in `docs/TROUBLESHOOTING.md` beyond the single added sentence. The worker must not edit `docs/SETUP.md`.

## Files

- Edit: `docs/TROUBLESHOOTING.md`

## Acceptance criteria

- [ ] `docs/TROUBLESHOOTING.md` contains a sentence stating that the Actions secret `DEEPINFRA_API_KEY` must be inference-only, must have a spend limit, and must not have the agents scope.
- [ ] No other file is changed in the PR.

## Verification

```bash
grep -n "inference-only" docs/TROUBLESHOOTING.md
```

Expected:
```
grep -n "inference-only" docs/TROUBLESHOOTING.md
```
Expected: a line number and the sentence containing `inference-only` (the grep output shows the matched line). The sentence must also mention a spend limit and that the key must not have the agents scope.

## Classification

- complexity: simple — a one-sentence docs-only change to a single file.
- risk: trivial — docs-only, no product, behavior, workflow, secret, or cost change (FACTORY.md treats docs-only as trivial).
- work_type: docs.
- Model routing and reason match the front matter; the harness fills the model fields.

## Cost forecast

Tokens in/cached/out and predicted cost are left for `factory-predict-cost.py` to route. A one-line docs change is expected to cost well under $0.10 and the $1 cap, so no split is planned.

## Manual steps for Michael

None. This is a docs-only change; no workflow, secret, setting, or dependency change is required. The /oc spec smoke test itself is part of issue #318's acceptance and is handled by the workflow, not this PR.

## Dependencies

None blocking.

## Worker prompt

Read issue #318 and `.factory/FACTORY.md` first. Add one sentence to `docs/TROUBLESHOOTING.md` stating that the Actions secret `DEEPINFRA_API_KEY` must be an inference-only key with a spend limit and must not have the agents scope. Place it where it is clearly visible to operators (for example near the top of the file in the setup note, or as a short line under an existing relevant heading). Do not change any workflow, script, or other file; edit only `docs/TROUBLESHOOTING.md`. Do not touch `docs/SETUP.md` or any owner-only file. Fill the PR template; tick only what you proved.
