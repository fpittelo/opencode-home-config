# MADR-0025: Model roster refresh — glm-5.3-flash review tier and new DeepSeek and MiniMax snapshots

- **Status:** accepted
- **Date:** 2026-11-14
- **Deciders:** @fpittelo (PO directive #431, 2026-11-14), @architect (author)

## Context

Per-agent model assignments were last set by MADR-0021 (2026-10-17) and corrected by the PO hotfix recorded in MADR-0023 (2026-10-18, #378/#379). On 2026-11-14 the PO directed a fresh roster refresh (#431) covering five roles, verbatim:

> "I want to refresh the agents models:"

| Agent | New model | Currently |
| :--- | :--- | :--- |
| `@architect` | `glm-5.3-flash` | `deepseek-v4.1-flash` |
| `@developer` | `deepseek-v4.1-flash-1017` | `glm-5.3-flash` |
| `@code-reviewer` | `glm-5.3-flash` | `deepseek-v4.1-flash` |
| `@devops` | `glm-5.3-flash` | `deepseek-v4.1-flash` |
| `@cyber-security` | MiniMax M3.1 Flash | `deepseek-v4.1-flash` |

The directive also prunes the retired snapshot: with all five moves executed, `deepseek/deepseek-v4.1-flash` (Sep 10 snapshot) has **no agent assigned**, and the PO decided (2026-11-14) to **remove it from the `opencode.jsonc` models list** rather than carry it unassigned. Its successor snapshot `deepseek/deepseek-v4.1-flash-1017` (Oct 17) takes over for `@developer`.

Catalog evidence (OpenRouter MCP, 2026-11-14): `deepseek/deepseek-v4.1-flash-1017` exists (Oct 17 snapshot; 1M ctx; tools + structured outputs; prompt $0.038/M vs $0.0507/M for the outgoing flash); `minimax/minimax-m3.1-flash` exists (Oct 19 snapshot; 1M ctx; prompt $0.15/M, off-peak $0.075/M). `z-ai/glm-5.3-flash` was already in the models list — the three agents moving **to** it require no catalog change.

## Decision Drivers

- **Governance:** superseding decisions MUST be recorded as MADRs and the single index must not contradict the live SSOT (`madr-adr` skill §1/§4); model-roster changes are a recorded lineage (0006 → 0021 → 0023 → **0025**).
- **PO directive:** the assignment table above is the PO's explicit choice for the 2026-11-14 refresh.
- **Cost awareness:** the security-triage role lands on a reasoning-mandatory model (see below); the cost implication must be recorded even though no capability or access changes.
- **Roster hygiene:** an unassigned snapshot is dead weight — the PO elected to prune it rather than carry it.
- **Immutability precedent:** ADR bodies are never rewritten (#378 AC4); partial supersession is annotated in the index only (0006→0021, 0011→0022, 0014→0018/0022 precedent).

## Considered Options

### Option 1: Record the refresh as MADR-0025 with the five assignments and the roster prune (chosen)

- Pros: records the superseding decision; index reflects the live state; supersession chain extended to 0025; the unassigned snapshot is pruned atomically with the assignments that orphan it.
- Cons: one additional ADR for a configuration state; the prune removes a selectable model from the catalog.

### Option 2: Apply the assignments only, keep the unassigned snapshot in the catalog

- Pros: minimal catalog churn; the snapshot remains manually selectable.
- Cons: leaves an orphaned roster entry the PO explicitly retired; contradicts the PO decision of 2026-11-14.

### Option 3: Rewrite MADR-0021/MADR-0023 assignment rows in place

- Pros: single in-place source.
- Cons: violates the ADR immutability rule (#378 AC4) and the point-in-time record principle.

## Decision Outcome

Chosen option: **"Option 1 — Record the refresh as MADR-0025 with the five assignments and the roster prune"**.

Per-agent assignments after this decision (live SSOT in `agents/*.md` front-matter):

| Agent | Before (MADR-0023 / live since #379) | After (this MADR) |
| :--- | :--- | :--- |
| `@architect` | `deepseek/deepseek-v4.1-flash` | `z-ai/glm-5.3-flash` |
| `@developer` | `z-ai/glm-5.3-flash` | `deepseek/deepseek-v4.1-flash-1017` |
| `@code-reviewer` | `deepseek/deepseek-v4.1-flash` | `z-ai/glm-5.3-flash` |
| `@devops` | `deepseek/deepseek-v4.1-flash` | `z-ai/glm-5.3-flash` |
| `@cyber-security` | `deepseek/deepseek-v4.1-flash` | `minimax/minimax-m3.1-flash` |

Unchanged (out of scope): `@scrum-master` on `glm-5.3-flash` (the #304 remediation lever stands), `@coach` on `glm-5.3-flash`, root default/small `gemini-3.8-flash`. The `glm-5.3-flash` review tier (architect + code-reviewer + devops) is the directive's central move.

**Model-list pruning:** `deepseek/deepseek-v4.1-flash` is removed from the `opencode.jsonc` `models` map (PO decision 2026-11-14). This removal is safe only **atomically with the assignment flip** — four agents referenced it until this change. `deepseek/deepseek-v4.1-flash-1017` and `minimax/minimax-m3.1-flash` are added to the map with display names `DeepSeek V4.1 Flash 1017` and `MiniMax M3.1 Flash`.

**MiniMax cost flag:** `minimax/minimax-m3.1-flash` is **reasoning-mandatory with default effort `max`** — a material cost consideration for the security-triage role. Its catalog description highlights agentic/coding/**cybersecurity** strengths, which is the rationale for the assignment. No capability or access change results; the cost/perf implication is recorded here for awareness only.

**Provenance note:** after this change no agent remains on the retired `deepseek/deepseek-v4.1-flash` (Sep 10) snapshot; `@developer` moves to its `-1017` successor.

**Supersession:** the **assignment rows** of MADR-0023 (its `@architect`/`@developer` rows) and the overlapping **assignment rows** of MADR-0021 are superseded by this ADR (index-annotated; both prior ADRs keep `Status: accepted` because their other decisions — MADR-0021's `@scrum-master` remediation, MADR-0023's supersession record — remain in force; the 0006/0011/0014 partial-supersession pattern). MADR-0021's **gate-role** content is untouched by this ADR.

## Consequences

- **Positive:** the review tier (architect + code-reviewer + devops) runs on `glm-5.3-flash` per the directive; the developer role moves to the cheaper, newer DeepSeek snapshot; the security-triage role gains a cybersecurity-tuned model; the orphaned snapshot is pruned; supersession chain 0006 → 0021 → 0023 → 0025 extended.
- **Negative:** `@cyber-security` on a reasoning-mandatory, `max`-effort model raises per-invocation cost — accepted and recorded; a new model on the security-triage role carries output-quality risk during the transition.
- **Mitigations:** quality gates unchanged (zero-warning CI + `@code-reviewer` SoD approval) and model-agnostic; observe the next sprint's security-triage findings and re-decide via a new MADR if needed.

## Addendum (2026-12-08)

**Review-tier assignment superseded for `@code-reviewer` (P3 of #513, PO-approved 2026-12-08).** `@code-reviewer` moves from `z-ai/glm-5.3-flash` to `anthropic/claude-sonnet-5.5` (#515). Rationale (#513 F1): the quality gatekeeper ran the fleet's lowest-capability model (intelligence index <36, absent from the coding rankings); sonnet-5.5 brings II 55 / Design Arena code ELO 1414 at low absolute cost given review volume. The accepted decision text above is unaltered. Still in force: the review-tier framing for `@architect` and `@devops` (MADR-0031 later superseded the `@architect` row), the `@developer` DeepSeek snapshot and the `@cyber-security` MiniMax assignment recorded above. `z-ai/glm-5.3-flash` stays in the roster — three agents continue to use it (@coach, @devops, @scrum-master).

## Addendum (2026-12-17)

**`@developer` and `@cyber-security` assignments superseded — both move to `deepseek/deepseek-v4.1-flash-1214` (#559, PO directive for Sprint 52).** The accepted decision text above is unaltered. Both affected assignment rows of this MADR are superseded:

| Agent | Before (this MADR / live until #559) | After (2026-12-17) |
| :--- | :--- | :--- |
| `@developer` | `deepseek/deepseek-v4.1-flash-1017` | `deepseek/deepseek-v4.1-flash-1214` |
| `@cyber-security` | `minimax/minimax-m3.1-flash` | `deepseek/deepseek-v4.1-flash-1214` |

**Catalog evidence (OpenRouter read-only catalog, queried 2026-12-17, no billed inference):** `deepseek/deepseek-v4.1-flash-1214` exists (canonical slug `deepseek/deepseek-v4.1-flash-20261214`, December 14 snapshot), `expiration_date: null` (unexpired), `context_length` 1,048,576, and its `supported_parameters` include `tools`, `parallel_tool_calls`, `structured_outputs`, `strict_tool_schemas` and `response_format` — every capability the two roles require. Reasoning is optional (default enabled, default effort `high`, efforts `max`/`high`/`low`/`none`). No cost or quality superiority claim is made; this is a directed snapshot migration.

**Model-list change (atomic with the two assignments):** `deepseek/deepseek-v4.1-flash-1214` replaces `deepseek/deepseek-v4.1-flash-1017` in the `opencode.jsonc` OpenRouter `provider.models` map, displayed as `DeepSeek V4.1 Flash 1214`. The two now-orphaned entries are pruned in the same change: `deepseek/deepseek-v4.1-flash-1017` (orphaned by the `@developer` flip) and `minimax/minimax-m3.1-flash` (orphaned by the `@cyber-security` flip). Both were re-checked immediately before pruning — no other `agents/*.md` referenced either model, so every OpenRouter agent assignment resolves to a catalog entry. MADR-0025/MADR-0031 orphan-prune precedent.

**Unchanged (out of scope):** every other agent assignment (`@architect` on `moonshotai/kimi-k3.1-pro`, `@code-reviewer` on `anthropic/claude-sonnet-5.5`, `@devops`/`@scrum-master`/`@coach` on `z-ai/glm-5.3-flash`), both agents' `temperature`, permissions and prompt bodies, root `model`/`small_model`/`default_agent`, all provider settings and API-key references, and the separate EPFL-AI provider model `deepseek-ai/DeepSeek-V4.1-Flash-1017` (MADR-0034). The MiniMax cost flag recorded above no longer applies to any assignment.

**Supersession:** the `@developer` and `@cyber-security` **assignment rows** of this MADR (index-annotated; this MADR keeps `Status: accepted`). Still in force: the review-tier framing for `@devops`, and `z-ai/glm-5.3-flash` stays in the roster for three agents.

## Addendum (2026-12-19)

**All-Flash roster refresh supersedes the `@code-reviewer`, `@cyber-security`, `@devops` and `@coach` assignments (#600; PO directive, 2026-12-19).** The accepted decision text and prior addenda are unaltered. Affected assignments:

| Agent | Before (live until #600) | After (2026-12-19) |
| :--- | :--- | :--- |
| `@code-reviewer` | `anthropic/claude-sonnet-5.5` | `mistralai/mistral-5-flash` |
| `@cyber-security` | `deepseek/deepseek-v4.1-flash-1214` | `mistralai/mistral-5-flash` |
| `@devops` | `z-ai/glm-5.3-flash` | `deepseek/deepseek-v4.1-flash-1214` |
| `@coach` | `z-ai/glm-5.3-flash` | `deepseek/deepseek-v4.1-flash-1214` |

**Preserved:** `@developer` stays on `deepseek/deepseek-v4.1-flash-1214` and `@scrum-master` stays on `z-ai/glm-5.3-flash` (the #304 remediation lever stands). `@architect` moves `z-ai/glm-5.4` → `mistralai/mistral-5-flash` under the same directive and is recorded in the MADR-0031 2026-12-19 addendum.

**Capability rationale (read-only OpenRouter catalog, queried 2026-12-19, no billed inference):** `mistralai/mistral-5-flash` carries the best Flash cyber index (65 vs 50 for `glm-5.3-flash` and 25 for `gemini-3.8-flash`) plus Strategy 57 / II 37, so it takes the two gate roles (`@code-reviewer`, `@cyber-security`), keeping the review/security gates on a different model family from the authoring roles; `deepseek/deepseek-v4.1-flash-1214` carries the best Flash coding-agent index (49), Design-Arena code ELO 1381, II 38, Engineering 41, parallel tool calls + strict tool schemas, 56 endpoints / 35 providers, so it takes `@devops` and `@coach` in addition to `@developer`. `@code-reviewer` moves off `anthropic/claude-sonnet-5.5` (II 52 / coding-agent 56) to the best Flash gate model as a conscious all-Flash trade-off directed by the PO; the Sonnet quality-gate uplift of the 2026-12-08 addendum is superseded, and a regression in review findings is the reopen trigger for a non-Flash gate decision.

**Model-list change (atomic with the assignments):** `mistralai/mistral-5-flash` is added to the OpenRouter `provider.models` map; the now-orphaned entries `anthropic/claude-sonnet-5.5` (orphaned by the `@code-reviewer` flip) and `z-ai/glm-5.4` (orphaned by the `@architect` flip per MADR-0031) are pruned after confirming no surviving OpenRouter assignment remains (MADR-0025 orphan-prune precedent). `deepseek/deepseek-v4.1-flash-1214` and `z-ai/glm-5.3-flash` stay in the roster.

**Reasoning effort pin (2026-12-19):** the model-level reasoning effort of the four roster models is pinned to each model's OpenRouter-recommended default via `options.reasoning.effort` in `provider.openrouter.models`: `mistralai/mistral-5-flash` → `high`, `deepseek/deepseek-v4.1-flash-1214` → `high`, `z-ai/glm-5.3-flash` → `max`, `google/gemini-3.8-flash` → `medium` (read-only OpenRouter catalog `reasoning.default_effort`, queried 2026-12-19). No per-agent `#variant` overrides; the catalog variants remain selectable.

**Unchanged (out of scope):** every agent's `temperature`, permissions and prompt bodies, root `model`/`small_model`/`default_agent` (Gemini 3.8 Flash), provider settings and API-key references, and the separate EPFL-AI provider model `deepseek-ai/DeepSeek-V4.1-Flash-1017` (MADR-0034).

## Addendum (2026-12-25)

**Price/performance roster rebalance supersedes the remaining assignment row and the root defaults (#673, PO-approved 2026-12-25).** The accepted decision text and prior addenda are unaltered. Affected assignments:

| Target | Before (live until #673) | After (2026-12-25) |
| :--- | :--- | :--- |
| `@scrum-master` | `z-ai/glm-5.3-flash` | `deepseek/deepseek-v4.1-flash-1214` |
| Root `model` / `small_model` | `google/gemini-3.8-flash` | `deepseek/deepseek-v4.1-flash-1214` |

**Bounded escalation model added:** `minimax/minimax-m4` is added to the OpenRouter `provider.models` catalog as the bounded escalation model for `@developer` (one-shot strong-tier session for a single issue after a reasoning-bound circuit-breaker trip — per-issue, never a standing assignment; `@developer` stays on `deepseek/deepseek-v4.1-flash-1214`). Its reasoning effort is pinned to the supported non-`max` effort `high`; read-only OpenRouter catalog evidence (queried 2026-12-25, no billed inference): canonical `minimax/minimax-m4-20261203`, `expiration_date: null`, 1,048,576 context, `supported_efforts` `max`/`xhigh`/`high`/`medium`/`low` with `default_effort: max` (reasoning mandatory), 3 endpoints (Modal, Fireworks, MiniMax) all status 0 with 100% 30m/5m/1d uptime. `moonshotai/kimi-k3.1-pro` is recorded as the alternative in the decision log only and is not added to the catalog.

**Model-list change (atomic with the assignments):** `google/gemini-3.8-flash` is orphan-pruned from the OpenRouter `provider.models` map after confirming no surviving assignment remains (root `model`/`small_model` moved to `deepseek/deepseek-v4.1-flash-1214` in the same change; MADR-0025 orphan-prune precedent). `z-ai/glm-5.3-flash` is retained in the catalog as the designated rollback entry for `@scrum-master`, with a comment noting the retention (no agent assignment remains on it).

**Unchanged (out of scope):** `@architect`, `@code-reviewer` and `@cyber-security` stay on `mistralai/mistral-5-flash`; `@developer`, `@devops` and `@coach` stay on `deepseek/deepseek-v4.1-flash-1214`; every agent's `temperature`, permissions and prompt bodies (except the `@developer` Markdown-body escalation clause, #673 AC5); `default_agent`, provider settings, API-key references and the separate EPFL-AI provider models (MADR-0034).

**Supersession:** the `@scrum-master` assignment row of this MADR and the MADR-0021 `@scrum-master` remediation lever are superseded (index-annotated; MADR-0021 and this MADR keep `Status: accepted`). Root `model`/`small_model` are no longer `google/gemini-3.8-flash`; the prior addenda's `google/gemini-3.8-flash` → `medium` reasoning-effort pin no longer applies (entry pruned). The change is recorded in [`decision-log.md`](decision-log.md) under #673; the supersession annotation lives in the index row of [`README.md`](README.md).
