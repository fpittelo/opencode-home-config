# MADR-0033: Vendor nine official OpenRouter skills as pinned instruction-only content

- **Status:** accepted
- **Date:** 2026-12-08
- **Deciders:** @fpittelo (PO decision), @architect (author), @cyber-security (APPROVE-WITH-CONDITIONS), @developer (implementation)

## Context

The HOME agent squad benefits from authoritative, current knowledge of the OpenRouter API surface (model catalog and pricing, benchmarks, TypeScript SDK, speech/vision/media APIs, analytics schema). OpenRouter publishes that knowledge as agent skills in the public repository https://github.com/OpenRouterTeam/skills. Vendoring the relevant skills into `skills/` makes them available to every agent through the existing description-match loading path, without new MCP servers, tools, permissions or credentials.

The initial premise — install "all 18" upstream skills because they are "passive knowledge files" — was **factually wrong**. The `@cyber-security` review found that the upstream set also ships executable TypeScript, npm dependency trees, remote-script install instructions (`curl | bash`), a self-suppressing approval gate, and account-scoped billing/prompt-history retrieval skills. Installing the full set would have introduced supply-chain, segregation-of-duties and nLPD exposure that no skill needs.

## Decision Drivers

- **Authoritative knowledge:** official OpenRouter documentation beats stale model knowledge for API usage, pricing and SDK migration.
- **Swiss nLPD privacy:** account-wide prompt-history, spend and generation data must never become agent-accessible.
- **Least privilege / supply chain:** no executable upstream content, no npm dependency trees, no remote-script installation paths, no key-minting guidance.
- **Reproducibility:** the vendored set must be exactly reconstructable from a pinned commit, and local edits must be detectable offline.
- **Proportional quality gate (MADR-0003):** new enforcement must be cheap, offline and per-push, not a new external dependency.
- **Availability without privilege escalation:** knowledge-only for all agents; the `openrouter_*` MCP namespace stays @architect/@coach-only (MADR-0008, #365).

## Considered Options

### Option 1: Vendor all 18 upstream skills as published

- Pros: no selection judgement; everything upstream offers is available.
- Cons: ships executable TypeScript scaffolders with shell + file-write tools, the largest npm dependency trees, remote-script install skills (`curl | bash`) with a self-suppressing approval gate, and account-wide billing/prompt-history retrieval — unacceptable under nLPD and the supply-chain posture; the "passive knowledge" premise is false.

### Option 2: Vendor the nine documentation-type skills, `SKILL.md` only, pinned

- Pros: covers the API knowledge agents actually need; no executable content, no dependency trees, no credentials; one file per skill keeps the gate surface small; byte-identical copies with SHA-256 provenance and an offline Tier A integrity gate.
- Cons: the excluded nine are unavailable; each bump is a manual, reviewed content-change PR.

### Option 3: Install upstream skills at runtime via `npx skills add` / `gh skill install`

- Pros: no vendored copy to maintain.
- Cons: writes outside the repository, non-deterministic content, unreviewable drift, bypasses the PR gate entirely — rejected.

## Decision Outcome

Chosen option: **Option 2 — vendor the nine documentation-type skills, `SKILL.md` only, pinned**, because it delivers the needed API knowledge while eliminating executable content, account-data access and unreviewable drift.

**Two-round PO scoping.** Round 1 (2026-12-08) approved "install the official OpenRouter skills, pinned, manual bumps". After the `@cyber-security` review corrected the all-18 premise, round 2 narrowed the scope to the nine documentation-type skills listed below; the excluded nine are recorded, not quarantined.

**Vendored set (exactly nine files, byte-identical at commit `a110aad6072364da5e8017efc7a7873262164b11`, 2026-12-08):** `openrouter-models`, `openrouter-benchmarks`, `openrouter-typescript-sdk`, `openrouter-agent-migration`, `openrouter-stt`, `openrouter-tts`, `openrouter-video`, `openrouter-images`, `openrouter-analytics-schema`. Provenance, per-file SHA-256 and the selection rule are recorded in `docs/vendor/openrouter-skills.md`.

**Excluded skills and rationale.**

| Skill | Rationale |
| :--- | :--- |
| `spawn-ori-eval` | Remote-script install (`curl \| bash`), self-suppressing approval gate, billed inference. |
| `install-ori-harness` | Same remote-script install class plus billed inference. |
| `openrouter-generations` | Account-wide prompt-history retrieval — nLPD personal-data exposure. |
| `openrouter-analytics` | Account-wide spend/usage analytics — financial/personal data. |
| `openrouter-analytics-query` | Query surface over the same account-wide analytics data. |
| `openrouter-oauth` | Key-minting/auth-flow guidance against a third-party alpha API. |
| `openrouter-decisions` | Auth-bound third-party alpha decision API — credential handling. |
| `create-agent-tui` | Scaffolder emitting an agent with shell + file-write tools; largest npm tree. |
| `create-headless-agent` | Same scaffolder class (shell + file-write tools, large npm tree). |

**Pin discipline.** The vendor is pinned to one 40-hex commit. A bump is a reviewed content-change PR: SHA update, full vendored-file diff, fresh gitleaks scan, `@code-reviewer` content review, and re-`@cyber-security` routing when security-relevant (MADR-0008). There is no scheduled drift workflow, no auto-update, no runtime install path.

**License.** Upstream declares no license (`license: null`). The files are reproduced byte-identically for attribution and usage as published; this repository claims no license over them and creates no LICENSE file on their behalf.

**Availability.** Knowledge-only for all agents through the existing skills loading path. No MCP, tool, permission or credential change: `OPENROUTER_API_KEY` is not introduced, no vendored skill is wired to `OPENROUTER_HOME_API_KEY`, and the `openrouter_*` MCP namespace remains @architect/@coach-only (MADR-0008, #365).

**Verdict.** `@cyber-security` **APPROVE-WITH-CONDITIONS** (2026-12-08, F1–F10); conditions C1–C11 are folded into the acceptance criteria of #502, and the conditions are satisfied by instruction-only selection (C1/C2), the provenance manifest and offline integrity gate (C3/C11), unchanged secrets and allowlist surfaces (C4/C5), and the untrusted-content rule (C7).

## Consequences

- **Positive:** agents gain authoritative OpenRouter API knowledge; zero executable upstream content; the vendored set is machine-verifiable offline and every local edit is caught per push; no new secrets, dependencies, MCP servers or permission changes.
- **Negative:** nine upstream skills are unavailable by design; bumps are manual and require a content review. A future upstream edit could trip gitleaks on placeholder keys — handled at bump time, never by allowlisting.
- **Mitigations:** the Tier A vendor-integrity gate (gate 19) plus the Tier B drift suite pin the inventory and the hashes; the untrusted-content rule keeps vendored text from ever acting as instructions; the excluded skills stay absent rather than quarantined, so no discovered skills path can activate them.

## Addendum (2026-12-24) — prune seven non-stack vendored skills from the vendored set (#649)

**Decision class:** dated annotation to the accepted decision above — no new MADR and no `decision-log.md` entry; the accepted text, title and Availability paragraph above are untouched.

**Context.** Of the nine vendored OpenRouter skills, only `openrouter-models` and `openrouter-benchmarks` serve HOME's Rust + Python portfolio; the other seven document a TypeScript SDK, migration, analytics schema, speech-to-text, text-to-speech, image generation and video generation — none of which HOME uses. Keeping them is unnecessary inventory under KIS/YAGNI (#180), and they were removed by Sprint 72 Story #649 (`@cyber-security` MADR-0008 APPROVE with the Gate 19 `ROW_RE` safeguard verified).

**Decision.** The `"Vendored set (exactly nine files…)"` count above is superseded **from nine files to two**:

- **Retained (byte-identical at commit `a110aad6072364da5e8017efc7a7873262164b11`):** `openrouter-models` (SHA-256 `e3d0b75557c7d021326e17e7b8bbfb3dc410b0024e117bb0d531a8c024023ece`) and `openrouter-benchmarks` (SHA-256 `6bfc172fe75e95c9b2f9df0510d61f5913663e123f70ae4d94e351a9401940fd`).
- **Pruned (non-stack / YAGNI):** `openrouter-typescript-sdk`, `openrouter-agent-migration`, `openrouter-analytics-schema`, `openrouter-stt`, `openrouter-tts`, `openrouter-images`, `openrouter-video` — recorded with rationale in `docs/vendor/openrouter-skills.md` under `Pruned skills (non-stack / YAGNI)`.
- **Unchanged:** the pinned commit, the nine excluded skills and their rationale, the Availability paragraph (Story 2.4 / MADR-0044 scope), the untrusted-content rule, and Tier A gate 19 (`check_vendor_integrity.py`) — its `ROW_RE` matches only the two live `Vendored files` rows, so pruned names never trip the integrity gate.

## Addendum (2026-12-24) — MADR-0044 narrows OpenRouter skill availability to @architect-only

**Decision class:** dated annotation to the accepted decision above — no new MADR and no `decision-log.md` entry; the accepted text above is untouched.

**Context.** [MADR-0044](0044-per-agent-skill-allowlisting-and-default-deny-skill-baseline.md) established the per-agent `permission.skill` allowlists with a root default-deny baseline, enforced offline by Tier A Gate 27 (`harness/config-validation/check_skill_scoping.py`) plus its Tier B suite. It explicitly narrows this record's Availability paragraph and records that a dated Availability addendum is appended here after Product Owner acceptance.

**Decision.** The **Availability** paragraph above ("Knowledge-only for all agents…") is superseded **from *all agents* to `@architect`-only** through the per-agent `permission.skill` allowlist (MADR-0044, Gate 27): the vendored `openrouter-models` and `openrouter-benchmarks` skills resolve `allow` only for `@architect` and `deny` for every other agent and built-in subagent. The `OPENROUTER_*` MCP namespace remains `@architect`/`@coach`-only (MADR-0008, #365).

**Unchanged.** The rest of MADR-0033 — the pinned commit, the two-file vendored set per the #649 addendum, the untrusted-data rule, the nine excluded skills and their rationale, and Gate 19 (`check_vendor_integrity.py`) — is unchanged, and the accepted text above is untouched.
