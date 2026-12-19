# MADR-0031: Model roster refresh — four catalog additions and @architect on Gemini 4 Carbon

- **Status:** accepted
- **Date:** 2026-11-22
- **Deciders:** @fpittelo (PO directive #489, 2026-11-22), @architect (author)

## Context

The PO directed a model roster refresh for `opencode-home-config` (#489, 2026-11-22) with two atomic moves: expand the `provider.openrouter.models` catalog in `opencode.jsonc` by four entries, and move `@architect` from `z-ai/glm-5.3-flash` to `google/gemini-4-carbon`.

Catalog evidence (OpenRouter API, 2026-11-22, 476-model catalog; re-verified at implementation time on #489):

| Requested slug | Status | Notes |
| :--- | :--- | :--- |
| `google/gemini-4-carbon` | present | canonical `20261110`; 1,048,576 ctx; $2/M prompt, $10/M completion; **reasoning mandatory**, supported efforts `high`/`medium`/`low`, default `medium` |
| `mistralai/mistral-large-4-0` | present | 1,048,576 ctx; $0.70/M prompt, $2.10/M completion |
| `moonshotai/kimi-k3.1-pro` | present | 1,048,576 ctx; $0.253/M prompt, $8.80/M completion |
| `typesafe/jev-1.13` | **absent** | only `typesafe/jev-router` exists under the `typesafe` vendor |
| `typesafe/jev-router` | present | 1,000,000 ctx; the PO-authorized substitute for the unavailable `typesafe/jev-1.13` |

The absent `typesafe/jev-1.13` was not silently substituted: the PO authorized `typesafe/jev-router` in a recorded decision on #489 (comment `7077272350`, 2026-11-22), and the exact substitute slug was re-verified against the live catalog before the entry was added.

Prior state: `@architect` was assigned `z-ai/glm-5.3-flash` by MADR-0025 (the 2026-11-14 roster refresh), which itself superseded the assignment rows of MADR-0023 and MADR-0021.

## Decision Drivers

- **Governance:** model-roster changes form a recorded lineage (MADR-0006 → 0021 → 0023 → 0025 → **0031**) and a superseding decision MUST be a MADR with the single index kept consistent (`madr-adr` skill §1/§4; #378/#408 audit precedent: unrecorded reassignments are a defect).
- **PO directive:** the four catalog additions and the `@architect` reassignment are the PO's explicit choice of 2026-11-22 (#489).
- **Cost awareness:** `google/gemini-4-carbon` is reasoning-mandatory at $2/M prompt / $10/M completion — a step up in cost from `z-ai/glm-5.3-flash` for the architect role; accepted by PO directive and recorded here.
- **KIS/YAGNI:** the change is additive-only — no catalog removals, no renames, no variant entries, no other agent touched.
- **Immutability precedent:** ADR bodies are never rewritten (#378 AC4); partial supersession is annotated in the index only (0006→0021, 0011→0022, 0014→0018/0022, 0025→0031 pattern).

## Considered Options

### Option 1: Add the four catalog entries and reassign @architect (chosen)

- Pros: executes the PO directive in one atomic change; the catalog gains the requested models; `@architect` lands on the PO-selected reasoning model; supersession chain extended to 0031; additive-only, so no agent loses access to a model.
- Cons: the architect role moves to a pricier reasoning-mandatory model; the substitute slug differs from the originally requested `typesafe/jev-1.13`.

### Option 2: Add the four catalog entries only, leave @architect on glm-5.3-flash

- Pros: no cost increase on the architect role.
- Cons: contradicts the PO directive; the reassignment would happen unrecorded later, which is the defect class the 0006→0025 lineage exists to prevent.

### Option 3: Substitute `typesafe/jev-router` without a recorded PO decision (or drop the fourth entry)

- Pros: none material — fewer entries or a smaller decision record.
- Cons: violates the "no substitution without PO decision" guard; dropping the entry ignores the authorized PO direction. Rejected.

## Decision Outcome

Chosen option: **"Option 1 — Add the four catalog entries and reassign @architect"**.

`provider.openrouter.models` in `opencode.jsonc` gains exactly four entries, appended after the pre-existing eight (no existing key reordered or modified):

| Slug | Display name |
| :--- | :--- |
| `google/gemini-4-carbon` | `Gemini 4 Carbon` |
| `mistralai/mistral-large-4-0` | `Mistral Large 4.0` |
| `moonshotai/kimi-k3.1-pro` | `Kimi K3.1 Pro` |
| `typesafe/jev-router` | `Jev Router` |

Agent assignment (live SSOT in `agents/*.md` front-matter):

| Agent | Before (MADR-0025) | After (this MADR) |
| :--- | :--- | :--- |
| `@architect` | `z-ai/glm-5.3-flash` | `google/gemini-4-carbon` |

Unchanged (out of scope): every other agent assignment — `@code-reviewer`, `@devops`, `@scrum-master`, `@coach` remain on `glm-5.3-flash`, `@developer` on `deepseek/deepseek-v4.1-flash-1017`, `@cyber-security` on `minimax/minimax-m3.1-flash`; root `model`/`small_model` remain `google/gemini-3.8-flash`; `default_agent` remains `architect`. No catalog entry is pruned or renamed.

**PO-authorized substitution:** `typesafe/jev-1.13` is absent from the OpenRouter catalog (verified 2026-11-22). Per the PO authorization recorded on #489 (comment `7077272350`, 2026-11-22), `typesafe/jev-router` is added in its place. No other substitution is authorized.

**Cost flag:** `google/gemini-4-carbon` is reasoning-mandatory with default effort `medium`; the architect role's per-invocation cost rises accordingly (accepted by PO directive). Quality gates are model-agnostic and unchanged.

**Supersession:** the `@architect` assignment row of MADR-0025 is superseded by this ADR (index-annotated; MADR-0025 keeps `Status: accepted` because its other assignment rows and its catalog-prune decision remain in force — the partial-supersession pattern).

## Consequences

- **Positive:** the roster carries the four PO-requested models; `@architect` runs on the PO-selected reasoning model; the decision lineage 0006 → 0021 → 0023 → 0025 → 0031 stays complete and index-consistent.
- **Negative:** a higher-cost, reasoning-mandatory model now drives the architect role; an authorized substitute (`jev-router`) occupies the catalog slot requested as `jev-1.13`.
- **Mitigations:** zero-warning CI and the `@code-reviewer` SoD approval are model-agnostic; the cost delta is accepted and recorded; the substitute is explicitly traced to its PO decision so no later reader mistakes it for a silent swap.

## Addendum (2026-12-08)

**`@architect` assignment superseded (P2 of #513, PO-approved 2026-12-08).** `@architect` moves from `google/gemini-4-carbon` to `google/gemini-4-neon` (#514). Verified live 2026-12-08: neon strictly dominates carbon — intelligence index 62 vs 60, Design Arena code ELO 1433 vs 1431, and exactly −25% at every routing tier (flex $1.50/$7.50 vs $2/$10; standard $3/$15 vs $4/$20; priority $5.40/$27 vs $7.20/$36), same 1,048,576 context. The accepted decision text above is unaltered; the carbon catalog entry is pruned (no live assignment remains — MADR-0025 orphan-prune precedent). The rest of this ADR (the four catalog additions, the `typesafe/jev-router` substitution, the supersession of MADR-0025's `@architect` row) stands.

## Addendum (2026-12-13)

**`@architect` assignment superseded in turn (#522).** `@architect` moves from `google/gemini-4-neon` to `moonshotai/kimi-k3.1-pro` (open-weight). Verified live 2026-12-13: kimi-k3.1-pro is the #1 open-weight model on the `@architect`-relevant benchmarks — Artificial Analysis Intelligence 47, Engineering 51, Strategy & Ops 58, Cyber 64; Design Arena code 1406 — with −56% to −74% real session cost over 10–49-turn harness sessions (implicit prompt caching plus non-mandatory reasoning). `google/gemini-4-neon` is orphan-pruned from `opencode.jsonc` (no live assignment remains — MADR-0025 orphan-prune precedent). The accepted decision text above and the 2026-12-08 addendum are unaltered.

## Addendum (2026-12-17)

**`@architect` assignment superseded in turn (#567; PO selection on #561, comment `7802884021`).** `@architect` moves from `moonshotai/kimi-k3.1-pro` to `z-ai/glm-5.4`, and the OpenRouter roster entry `moonshotai/kimi-k3.1-pro` is replaced by `z-ai/glm-5.4` with display name `GLM 5.4`. Kimi is orphan-pruned from `opencode.jsonc` after confirming no surviving OpenRouter agent assignment remains (the separate EPFL-AI provider keeps its own `moonshotai/Kimi-K3.1-Pro` entry unchanged — MADR-0034; MADR-0025 orphan-prune precedent). Live read-only OpenRouter evidence revalidated at implementation time on 2026-12-17: exact ID `z-ai/glm-5.4` (canonical `z-ai/glm-5.4-20261202`) present and unexpired (`expiration_date: null`), 1,048,576-token context, tools + structured outputs supported, reasoning mandatory with default effort `max`, and usable provider endpoints (PrimeIntellect, Amazon Bedrock, Mistral, Modal, Friendli, Crusoe, BaseTen, Z.AI, Alibaba, Inferact vLLM). Default displayed pricing is $1.40/M prompt and $4.40/M completion; no paid inference or benchmark evaluation was run and no session-cost savings are claimed. All other agent assignments, architect temperature, permissions and prompt body, root models, provider settings, API keys and the EPFL-AI roster remain unchanged. The accepted decision text above and the prior addenda are unaltered.

## Addendum (2026-12-19)

**`@architect` assignment superseded (#600; PO all-Flash roster directive, 2026-12-19 — architect exception on Mistral 5 Flash).** `@architect` moves from `z-ai/glm-5.4` to `mistralai/mistral-5-flash`, and `mistralai/mistral-5-flash` (display name `Mistral 5 Flash`) is added to the OpenRouter `provider.models` roster. `z-ai/glm-5.4` is orphan-pruned from `opencode.jsonc` after confirming no surviving OpenRouter agent assignment remains (MADR-0025 orphan-prune precedent). Live read-only OpenRouter evidence (queried 2026-12-19, no billed inference): exact ID `mistralai/mistral-5-flash` (canonical `mistralai/mistral-5-flash-20261217`, December 17 snapshot), `expiration_date: null`, 1,048,576-token context, tools + structured outputs + `response_format` supported (no `parallel_tool_calls` / `strict_tool_schemas`), reasoning mandatory with default effort `high` (max/high/low), one Mistral endpoint (status 0, uptime 100%), displayed price $0.105/M prompt and $0.30/M completion (cache read $0.01/M); read-only AA catalog signals II 37, Strategy 57, Cyber 65, Engineering 40, coding-agent 43. No benchmark evaluation was run and no session-cost savings are claimed. The model-level reasoning effort is pinned to the OpenRouter-recommended default `high` (`options.reasoning.effort` on the `mistralai/mistral-5-flash` catalog entry), explicit rather than inherited. All other agent assignments (recorded in the MADR-0025 2026-12-19 addendum), architect temperature, permissions and prompt body, root models, provider settings, API keys and the EPFL-AI roster remain unchanged. The accepted decision text above and the prior addenda are unaltered.
