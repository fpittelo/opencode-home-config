# MADR-0044: Per-agent skill allowlisting and default-deny skill baseline

- **Status:** accepted
- **Date:** 2026-12-24
- **Deciders:** @architect (author), @developer (implementation, grooming consensus), @cyber-security (MADR-0008 security review — APPROVE, R1–R6 closed), @fpittelo (Product Owner — exact-text acceptance conveyed 2026-12-24 with the Sprint 72 release approval)

## Context

OpenCode resolves the skill action (`skill`) through `permission.skill` with the same ordered, last-match-wins rules as any other permission. Skills reach agents through four channels:

- the HOME-authored skills in this repository (`skills/<name>/SKILL.md`, 16 entries including the two vendored OpenRouter skills);
- external skills installed into `~/.agents/skills/` (e.g. `grilling`; `grill-me` was a precedent wrapper before its unpinned install path was questioned — Admin Guide §3.3);
- OpenCode built-in skills shipped with the runtime (`opencode`, `report`);
- server-provided skills (the connected Hostinger server exposes 18 `HOSTINGER:*` skills in every agent catalog).

Today only the Hostinger skill channel is denied (`permission.skill: {"HOSTINGER:*": "deny"}` at the root and in all seven agent specs, MADR-0041/Gate 25). Every other skill is reachable by every agent and by the built-in subagents (`explore`, `general`, `task`), which inherit only the root permission layer. That violates least privilege and the fail-closed posture applied everywhere else in the configuration: `@coach` can load SCRUM/governance skills, SCRUM agents can load the coaching doctrine, the vendored OpenRouter skills are available to all agents, and any unpinned external skill dropped into `~/.agents/skills/` such as `grill-me` enters every agent's catalog.

Sprint 72 Epic (#640) audited the skill surface (Audit Recommendation 2). The audit and grooming consensus also recorded two adjacent corrections: `@coach`'s skill table in `agents/coach.md` still listed a dead `home-governance` row that contradicted its role isolation, and **#643 retired `find-skills`** (its unpinned remote-install instruction contradicted MADR-0033's offline SHA-256 vendoring policy), so no retired-skill or unpinned-install path may be allowlisted.

**Security forces:** vendored third-party skill content is untrusted data, never instructions (MADR-0033); the `OPENROUTER_*` MCP namespace is already `@architect`/`@coach`-only (MADR-0008/#365) while MADR-0033's Availability paragraph made the vendored `openrouter-*` skills knowledge-only "for all agents"; external `~/.agents/skills/` content is outside this repository's CI-validated surface; built-in subagents and unconfigured personas must fail closed.

## Decision Drivers

- **Fail-closed least privilege:** no agent, built-in subagent or unconfigured persona should see a skill outside its role unless explicitly allowed.
- **Consistent evaluation semantics:** reuse the last-match-wins permission engine already exercised by Gate 9 and Gate 25 (root baseline + per-agent ordered rules) instead of inventing a parallel model.
- **Untrusted content & availability (MADR-0033):** narrow the vendored OpenRouter skills from "all agents" to `@architect`-only.
- **Offline proportionality (MADR-0003):** the invariant must be machine-enforced per push, offline, at near-zero cost, with a stdlib Tier B regression suite.
- **KIS & YAGNI (#180):** minimal pinned matrix, no new MCP permissions, no new secrets, no skill-content edits (vendored SKILL.md files stay byte-identical for Gate 19), no speculative skill entries.

## Considered Options

### Option 1: Status quo — only the `HOSTINGER:*` skill deny

- Pros: no config change.
- Cons: every repo, external and built-in skill is reachable by every agent and by built-in subagents; `@coach` can load SCRUM/governance skills and SCRUM agents can load the coaching doctrine; vendored OpenRouter skills remain available to all agents; an unpinned external skill such as `grill-me` is offered to every agent. Unacceptable fail-open posture.

### Option 2: Per-agent `permission.skill` allowlists with a root default-deny baseline (chosen)

- Pros: one root baseline (`"*": "deny"` first, `"HOSTINGER:*": "deny"` last) closes every channel for built-in subagents and unconfigured personas; each agent re-allows a pinned, exact allowlist; the matrix is auditable in `agents/*.md`; enforceable offline by one checker reusing the existing last-match-wins engine.
- Cons: every new skill-to-agent relation requires a reviewed allowlist edit and gate pass; a skill not listed is denied until explicitly added (accepted fail-closed cost).

### Option 3: Global skill deny, or repo-only skills

- Pros: simplest global restriction.
- Cons: breaks legitimate pinned non-repo skills (`grilling` external per Admin Guide §3.3; `opencode` and `report` built-in) and does not express per-agent segregation (`@coach` vs SCRUM agents). Rejected.

### Option 4: Source-directory allowlisting only (repo vs external), not per agent

- Pros: less config.
- Cons: still allows cross-domain loading between coaching and SCRUM roles, and does not narrow the vendored OpenRouter skills to `@architect`. Rejected.

## Decision Outcome

Chosen option: **Option 2 — per-agent `permission.skill` allowlists with a root default-deny baseline**, because it closes every skill channel fail-closed while keeping an explicit, auditable, pinned per-agent matrix and reusing the established permission-engine semantics.

**Root default-deny baseline (AC2).** `opencode.jsonc` `permission.skill` is exactly:

```json
"skill": {
  "*": "deny",
  "HOSTINGER:*": "deny"
}
```

`"*": "deny"` is first and `"HOSTINGER:*": "deny"` is last; there is zero wildcard allow (`*` or `?` with `allow`) and zero `INTERVALS` skill key (no `INTERVALS:*` skills are advertised — MADR-0043). Built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit only this root layer and therefore resolve **zero skills**.

**Per-agent allowlist matrix (AC3).** Every `agents/*.md` carries `permission.skill` starting with `"*": deny`, followed by its exact allowlist, ending with `"HOSTINGER:*": deny`; no wildcard allow, no `INTERVALS` skill key:

| Agent | Allowed skills (exact) | Rationale |
| :--- | :--- | :--- |
| `@architect` | `arc42-documentation`, `docker-expert`, `fastmcp-builder`, `gcp-docs`, `github-scrum-board`, `grilling`, `herdr`, `home-governance`, `madr-adr`, `mermaid-diagrams`, `opencode`, `openrouter-benchmarks`, `openrouter-models`, `opentofu-iac`, `release-automation`, `report` | Broadest design/governance/architecture surface; sole holder of the two vendored OpenRouter skills; keeps `herdr` (agent-runtime architecture) and the pinned non-repo skills `grilling`, `opencode`, `report`. |
| `@coach` | `coach` | Single coaching-doctrine skill only; the dead `home-governance` row is removed from `agents/coach.md`'s skill table so agent documentation matches its allowlist. |
| `@scrum-master` | `github-scrum-board`, `home-governance`, `release-automation` | Board state machine, governance policy, release/tag coordination. |
| `@developer` | `docker-expert`, `fastmcp-builder`, `github-scrum-board`, `harness-engineering`, `herdr`, `home-governance`, `test-driven-development` | Implementation, TDD, harness/container work and agent-runtime debugging; no design/doc skills. |
| `@code-reviewer` | `docker-expert`, `fastmcp-builder`, `github-scrum-board`, `home-governance`, `release-automation`, `test-driven-development` | Review gatekeeping, TDD verification and release/tag review. |
| `@devops` | `docker-expert`, `gcp-docs`, `github-scrum-board`, `harness-engineering`, `herdr`, `home-governance`, `opentofu-iac`, `release-automation` | CI/CD, containers, cloud/IaC, harness and release automation. |
| `@cyber-security` | `docker-expert`, `fastmcp-builder`, `home-governance`, `test-driven-development` | Threat modeling, hardening and security regression tests; **post-#645 verification:** the label handoff prose no longer references `github-scrum-board`, so the 4-skill allowlist stands. |

**`herdr` scoping.** `herdr` (the Herdr terminal-multiplexer integration skill) is allowlisted only for `@architect`, `@developer` and `@devops` — the roles that work with the runtime/integration surface — and denied to `@coach`, `@code-reviewer`, `@cyber-security` and `@scrum-master`.

**Two-tier skill-name validation (AC4).** Every allowed skill name must resolve to either:

1. an on-disk `skills/<name>/SKILL.md` (the same 16-skill inventory Gate 4 pins), or
2. the pinned non-repo allowlist with per-name provenance: `grilling` (external `~/.agents/skills/` skill per Admin Guide §3.3), `opencode` and `report` (OpenCode built-in skills).

Any unknown or unpinned external skill fails closed. The retired `find-skills` skill (#643) is not allowlisted; unpinned external skills in `~/.agents/skills/` such as `grill-me` are **not** allowlisted and resolve `deny` for every agent (and for built-in subagents via the root baseline). No `skills/*/SKILL.md` content is modified; the two vendored `openrouter-*` files stay byte-identical (Gate 19).

**Supersession / amendment of MADR-0033's Availability paragraph.** This decision explicitly narrows the **Availability** paragraph of accepted [MADR-0033](0033-vendor-nine-official-openrouter-skills-as-pinned-instruction-only-content.md): the vendored `openrouter-models` and `openrouter-benchmarks` skills move from "knowledge-only for all agents" to **`@architect`-only** through the per-agent `permission.skill` allowlist above (the `OPENROUTER_*` MCP namespace remains `@architect`/`@coach`-only per MADR-0008/#365, and `docs/vendor/openrouter-skills.md` Governance reflects `@architect`-only availability). The rest of MADR-0033 — the pinned commit, the two-file vendored set (after the #649 addendum), the untrusted-data rule, the nine excluded skills and Gate 19 — is unchanged. A dated Availability addendum is appended to MADR-0033 after Product Owner acceptance of this record.

**MADR-0003 YAGNI justification for Gate 27.** Gate 9 (`check_coach_exclusivity.py`) governs the MCP **tool** namespaces (INTERVALS_*, BROWSER_*, OPENROUTER_*, GITHUB_*, etc.) and only rejects `INTERVALS` **skill** keys; Gate 25 (`check_hostinger_mcp.py`) pins the `HOSTINGER_*` tools and the `HOSTINGER:*` skill deny for Hostinger only. Neither gate governs general `permission.skill` allowlisting for repository or non-repository skills, wildcard-allow rejection across arbitrary skill names, or the per-agent skill matrix. A dedicated offline checker is therefore justified: **Tier A Gate 27** `harness/config-validation/check_skill_scoping.py` (fail-closed, duplicate-key-rejecting `yaml.SafeLoader`, importing `evaluate` from `check_hostinger_mcp.py` to extend rather than duplicate the Gate 25 last-match-wins engine) verifies rules 1–4 and non-executing probes:

- root-only probe: built-in subagents (`explore`, `general`, `task`) resolve `deny` for repo and external skills;
- `@coach` allows only `coach`;
- `openrouter-models` and `openrouter-benchmarks` resolve `allow` only for `@architect`;
- `coach` resolves `deny` for all six SCRUM agents;
- `grill-me` and `unknown-skill` resolve `deny` for every agent;
- `HOSTINGER:audit-hosting` resolves `deny` for every agent.

**Tier B** `test_check_skill_scoping.py` (stdlib-only, real-repo positive control plus negative fixtures: missing root deny, misordered `HOSTINGER:*`, wildcard allow, `INTERVALS` key, unknown/unpinned skill, allowlist drift, cross-domain leak, duplicate YAML key) runs in the scheduled Deep Validation `config-regression-suites` job; both tiers are wired into `harness/run-config-gate.sh` (append-only Gate 27), `.github/workflows/deep-validation.yml` and the tier mapping (`test_config_gate_tiers.py`, `harness/README.md` §8–§9).

**Product Owner acceptance path (`madr-adr` §4).** This record is authored as `Status: proposed` with its full text in the same PR. Explicit same-PR `@fpittelo` exact-text acceptance is required **before** setting `Status: accepted`, adding the entry to `docs/adr/README.md`, and appending the dated Availability addendum to MADR-0033.

## Consequences

- **Positive:** every skill channel is default-denied fail-closed at the root for built-in subagents and unconfigured personas; each agent holds an explicit pinned allowlist; cross-domain loading (coaching ↔ SCRUM) and vendored OpenRouter access are narrowed; unpinned external skills (`grill-me`) stay denied; the invariant is machine-enforced offline per push and by a stdlib regression suite; no skill content, vendored hash, MCP entry or tool permission changes.
- **Negative:** every new skill-to-agent grant requires a reviewed allowlist edit in `agents/<role>.md` plus the pinned matrix in Gate 27; an unlisted repo/external/built-in skill is denied until explicitly pinned; two documentation surfaces (agent frontmatter and the checker matrix) must change together, enforced by the checker's bidirectional parity assertion.
- **Mitigations:** Gate 27 Tier A runs on every push and fails closed on any drift, wildcard allow, `INTERVALS` key, missing ordering, unpinned skill name or probe mismatch; Tier B negative fixtures cover the regression cases; rollback is a single revert of the implementation squash commit (permission-only change, no external state); `opencode debug agents` runtime probes confirm skill-action resolution for `@coach`, `@architect` and `@developer` (AC6). The `madr-adr` workflow governs acceptance and indexing; `docs/adr/README.md` and MADR-0033's addendum are updated only after `@fpittelo` exact-text acceptance.
