# Model routing

## Factory runs (GitHub Actions + DeepInfra)

GitHub Actions workers (OpenCode + DeepInfra) read **`.factory/models.yaml`** for:

- Dated DeepInfra **standard-tier** prices (input, cached input, output per million tokens), with source URLs and `checked_at` dates
- **`default_model`** and **`fallback_model`** (two-line routing; issue #412)
- **Budget** caps (`deepinfra_monthly_limit_usd`, per-issue cap and target, Actions minutes warning)

Scripts read `models.yaml` directly; do not duplicate prices in this file.

**Default worker model:** `deepseek-ai/DeepSeek-V4-Flash-0731` for build, fix, and `/oc spec` runs. **Strong fallback:** `Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo` when the issue has the GitHub label **`model:strong`**. Owner override: non-empty `model_override_reason` in the approved spec keeps the spec's `model` id.

Adopter issue labels such as `complexity:simple` or `work_type:code` classify the spec for the harness; they do **not** change which DeepInfra model runs (#412). Pinned adopters that still ship legacy `routing_rules:` in a starter `models.yaml` are supported until they sync the template.

**How a run gets its model (#91/#92).** `/oc` and `/oc fix` never let the worker pick. Before OpenCode is installed, `scripts/factory-run-start.sh` → `scripts/factory-run-start.py` calls `scripts/factory-route-model.py`, checks recorded spend against the cap, and the agent step passes that exact id to OpenCode as a fixed `--model` (`OC_MODEL`).

- **Inputs:** the approved spec plus optional `issue-labels.txt` from the context step (`model:strong` only).
- **Cap:** refuse when **prior** recorded spend on the issue (`factory/runs` + trusted run-record comments) is at or over `budget.issue_cap_usd` ($1). There is **no preflight cost prediction**.
- `/oc spec` preflight (`scripts/opencode-spec-draft.py preflight`) uses the same default/fallback pick and the same prior-spend cap before the spec worker runs.

**Spend rules (unchanged):** never enable on-demand spend (Cursor or elsewhere). Workers and the manager stay within the issue cap ($1 hard, $0.15 target as **post-run** accounting on run records) and the Actions-only DeepInfra key limit ($10/month per `.factory/DECISIONS.md`).

### Two-tier utilization waterfall (optional, #127)

After the DeepInfra open-weights loop is proven end-to-end, the factory may use a **simple two-tier** policy. Tier 1 is required; tier 2 is optional headroom spend only.

| Tier | When | What runs | Marginal model spend |
|---|---|---|---|
| **Primary backbone** | Always | GitHub Actions + OpenCode + DeepInfra (`/oc`) | Transparent per-token DeepInfra pricing; works with **zero** subscription pool regardless of weekly reset |
| **Optional $0 bonus** | Only when tier 1 is healthy **and** the shared weekly hosted-agent subscription pool has comfortable headroom before reset (enough for 3–4 Factory Manager coordination turns without starving coordination) | Factory Manager may dispatch **complex** specs, architecture spikes, or thorny multi-file builds to a **hosted cloud agent** (pin model per table below) | $0 incremental while pool headroom lasts |

**Fallback:** As weekly pool usage rises, or credits disappear, drop straight back to DeepInfra `/oc` for all coding work. If subscription credits vanished tomorrow, `/oc` alone still runs the full factory unchanged (zero lock-in).

**Factory Manager rules for tier 2:**

1. Never starve manager/coordinator runs: reserve headroom before launching bonus-tier build agents.
2. Pin the model on every hosted launch (see the cloud-agent table below); record harness, provider, model, and cloud run id in the PR body (`AI disclosure`) so run records and `fct_agent_runs` can compare DeepInfra `/oc` vs optional cloud runs.
3. Raw third-party **Console API keys** (e.g. billed `api.x.ai` usage) stay **out of GitHub Actions** unless a later decision explicitly allows them—they bill separately from the shared subscription pool and are not part of the optional $0 waterfall.

**Spend rules still apply:** tier 2 does not turn on on-demand subscription spend. Tier 1 issue caps and DeepInfra monthly limits still govern `/oc` runs.

---

## Hosted cloud agents (Factory Manager + backup workers)

How the Factory Manager picks a model for each **hosted cloud agent** it launches. The goal is the cheapest model that can do the job well, with escalation only when needed. Each repo may tune this table; keep the structure.

Defaults below assume a plan with two monthly pools:
- **Included vendor models** (e.g. `composer-2.5`, `grok-4.7`): larger included allowance; use first.
- **Other models** (third-party IDs): small allowance at API prices; exceptions only.

Recheck list prices in your provider's model catalog when updating this table.

## Routing table

| Work | Model (pin it) | Pool |
|---|---|---|
| **Simple**: docs, typos, issue filing, rebases, Dependabot, playbook syncs | `composer-2.5` | Included |
| **Standard**: features, bug fixes, UI | `composer-2.5`; escalate to `grok-4.7` (effort medium) after one failed attempt | Included |
| **Complex**: workflows, algorithms (clustering, ML), data stores, security, multi-file refactors, tech specs | `grok-4.7` (effort high) | Included |
| **Writing**: product specs, roadmap, methodology / user-facing copy | `grok-4.7` (effort medium) | Included |
| **Agent review** | A different model than the builder | Included |
| **Stuck after two included-model attempts**, or a second opinion on high-risk work | `claude-opus-5-5` or `gpt-5.6-sol` | Other — only if the pool has room or a human approves |
| **DeepInfra `/oc` strong tier** | Label the issue `model:strong` before `/oc` | DeepInfra fallback model in `models.yaml` |

## Cost rules

0. **Rate complexity first.** Every issue gets a triage line on the issue and in the PR body (`Complexity: simple|standard|complex — reason; Risk: …; Model: …`) before any launch. Complexity words are separate from risk class (trivial/normal/high), which sets the merge gate. When in doubt between standard and complex, pick complex (`grok-4.7`): a failed cheap attempt costs more than the difference.
1. **Always pin the model** on every launch. Don't leave it on Auto — Auto can route to a third-party model and draw from Other Models.
2. **No Fast mode, no long-context (500k / 1M) variants** unless a human asks; both roughly double the price.
3. Escalate one step at a time, and say why on the issue.
4. Record the model used and the cloud agent run ID(s) in the PR body (AI disclosure). The run IDs let dev cost be matched to each PR later. A cloud agent's token may not be able to comment; if so, the manager posts that agent's reviews and reports.

5. **Outside coding agents** (outside the default harness) need the owner's explicit cost yes; then add their row here and an entry in DECISIONS before first use. They run the same loop and gates.

## When limits are hit

- **Other pool used up** → keep working on included models only. Don't ask; don't enable on-demand.
- **Included pool used up** → finish nothing new. Tell the human and ask: enable on-demand spending, or wait for the monthly reset.
- **Never turn on on-demand spending yourself.**

## Human's editor default

Recommended default for unpinned launches: `composer-2.5` (cheapest included tier). Escalate to `grok-4.7` for hard work.

## Local open-weights harness (retired as default, optional)

**Status:** Retired as the default worker path (see `.factory/VISION.md` §14–15). Actions + DeepInfra (`/oc run`) is the standard. This section remains for optional desktop Cursor runs when needed.

The human runs a local desktop harness with their own key for an OpenAI-compatible provider and follows the approved spec **Worker prompt** (see `skills/local-open-weights-run.md`). Default filled-in provider: **DeepInfra** (base URL `https://api.deepinfra.com/v1/openai`). Same loop, review and human gates as cloud runs; only the harness and model change.

**Cloud vs local:** hosted cloud agents use the model they were launched with. Local agents use the model named in the spec worker prompt and follow `skills/local-open-weights-run.md`.

**Default model:** `Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo` for every tier and all agentic runs (approved by the human, 2026-10-27). The other rows are kept but each needs a test first.

| Use | DeepInfra model ID (pin it) | Price / 1M tokens (in / out) | Status |
|---|---|---|---|
| **Default — every tier (S / M / L), all agentic runs** | `Qwen/Qwen3-Coder-480B-A35B-Instruct-Turbo` | $0.30 / $1.00 | **Default** |
| **S** — simple | `deepseek-ai/DeepSeek-V4-Flash` | $0.09 / $0.18 | Needs test¹ |
| **M** — standard writing | `moonshotai/Kimi-K2.6` | $0.75 / $3.50 | Needs test¹ |
| **L** — complex, high-risk code, specs, user-facing / high-stakes writing | `deepseek-ai/DeepSeek-V4-Pro` | $1.30 / $2.60 | Needs test¹ |

¹ **Needs test:** some desktop harnesses do not return `reasoning_content` after tool calls; thinking-mode DeepSeek V4/Kimi may fail with 400. Use only after a short local test with thinking off passes.

Checked 2026-10-27 on https://deepinfra.com/models (model pages) and https://api.deepinfra.com/v1/openai/models. Re-check IDs and prices before relying on them; providers retire models.

**Caching and context.** DeepInfra prefix caching is automatic (https://docs.deepinfra.com/chat/prompt-caching), so keep the shared prefix stable: put the handoff prompt first and keep it stable, with no timestamps; don't switch models, rules or tools mid-run; keep issues small; start a new chat at about 60-70% of the context window; verify caching with `usage.prompt_tokens_details.cached_tokens` in the API response and the DeepInfra usage page.

- **Strongest tier for high stakes.** Specs, user-facing or high-stakes writing and high-risk work use the **L** row once it has passed the local test; until then they run on the default model and keep the full review and human gates.
- **Per-issue budget** (owner, 2026-10-28): each issue aims for under $0.10 of provider spend; complex (L) issues may go higher but never above a hard cap of $1 per issue. Split any issue likely to need more. When spend gets close to $1, the local agent or human stops and comments on the issue with the spend so far.
- Pin the model ID exactly as listed; no long-context or priority tiers unless a human asks.
- The API key lives only in the human's local editor settings or environment — **never** in the repo, an issue, or a PR.