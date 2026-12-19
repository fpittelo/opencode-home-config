# MADR-0039: Preserve independent reviewer SoD for GitHub formal reviews

- **Status:** accepted
- **Date:** 2026-12-19
- **Deciders:** @architect (author), @cyber-security (MADR-0008 design review — APPROVE, #609 comment 7867774594), @fpittelo (Product Owner — Option A direction in #609 comment 7867691064; exact-text and controlled documentation-exception acceptance in #609 comment 7867796113)

## Context

#607 and the independent @cyber-security triage confirmed a machine/prose contradiction in the GitHub formal-review workflow:

- `harness/config-validation/github-mcp-tool-classification.json:12-20` and `:307-315` list `add_comment_to_pending_review` and `pull_request_review_write` as allowed for all five `GITHUB_OAUTH` agents: `architect`, `cyber-security`, `developer`, `devops`, and `scrum-master`.
- The corresponding agent frontmatter does not deny those tools. Gate 9’s read-only resolver returns **allow/allow for both tools for all five OAuth agents** and **deny/deny for @code-reviewer**. Gate 9 passes because it verifies classification/frontmatter agreement, not the independent-review governance rule.
- `GITHUB_OAUTH` acts as `@fpittelo`, while `home-governance` and `agents/code-reviewer.md` reserve formal review decisions to the independent `@devfpittelo` identity through `GITHUB_CODE_REVIEWER`.
- MADR-0036 decision D4 was marked **final**, but its deny table omitted these two tools. The contradiction therefore cannot be resolved by silently treating the current table as the intended policy or by editing prose alone.

The risk is rated **Medium**: review integrity, attribution, and separation of duties are weakened. No direct self-approval or merge bypass was demonstrated, and no GitHub write probe was performed. Pending-review comments are included because they are the first stage of the same formal-review workflow and can shape the evidence on which a formal decision depends.

@fpittelo selected **Option A** as the decision direction in #609 comment 7867691064. That selection authorizes preparation and review of this record; it is not acceptance of this exact text and not authorization for permission or classification implementation.

## Decision Drivers

- **Independent review and attribution:** formal approvals and change requests must remain with `@devfpittelo`, not the PR author identity (`home-governance`, MADR-0008, and the reviewer specification).
- **Least privilege:** `GITHUB_OAUTH` has write-capable `repo` reach across repositories available to @fpittelo; formal-review capability must not be broader than the governance decision requires.
- **Machine/prose alignment:** classification, ordered agent denies, gate-9 resolution, fixtures, agent specifications, and arc42 must express the same authority model.
- **Evidence honesty:** the decision must distinguish the confirmed allow resolution from unproven claims of self-approval or merge bypass.
- **Minimal blast radius and rollback:** preserve every unrelated OAuth capability, identity, scope, board transition, release rule, and reviewer control; provide before/after resolver evidence and a revert path.
- **Decision-record discipline:** D4 is narrowed only for these two tools through a new MADR and a dated MADR-0036 addendum; accepted history is not silently rewritten.

## Considered Options

### Option 1: Preserve independent reviewer SoD (selected direction)

Remove both formal-review workflow tools from every OAuth agent’s allowed set and add explicit ordered denies for all five OAuth agents. Formal review remains exclusively with `@devfpittelo` through `GITHUB_CODE_REVIEWER`.

- Pros: restores machine/prose alignment; preserves independent attribution and least privilege; bounds the change to two tools and their directly dependent classification, gate, fixture, specification, and architecture records.
- Cons: removes flexibility for OAuth agents to create or submit review content; requires a focused permission/gate change and explicit narrow supersession of D4. Legitimate future exceptions would need a new decision.

### Option 2: Permit owner-OAuth formal reviews

Keep some or all current OAuth allows and change governance to permit formal reviews under @fpittelo, with new compensating attribution and independence controls.

- Pros: matches the current resolver result and avoids the immediate deny-table change.
- Cons: weakens the documented independent-review boundary and expands the owner identity’s formal-review reach across its available repositories. GitHub’s self-approval restrictions do not provide a complete governance control. This option requires explicit risk acceptance and a new control design; it is not recommended.

### Option 3: Defer and retain the current state as an accepted residual

Make no permission or governance change now and record the contradiction as accepted residual risk.

- Pros: avoids immediate configuration and documentation churn.
- Cons: leaves a confirmed Medium review-integrity contradiction unresolved. This option would require an explicit rationale, compensating controls, and an expiry/review trigger; it is not recommended.

## Decision Outcome

Chosen option: **Option 1 — Preserve independent reviewer SoD**, because independent attribution and least privilege outweigh the focused classification, deny-list, gate, and documentation changes. This is the PO-selected direction recorded in #609 comment 7867691064.

**Status changed to `accepted` after @fpittelo approved the exact proposed text and controlled documentation-only exception in #609 comment 7867796113** (proposed-text SHA-256 `40369b2aa1de792e916c1005bdf5c66a749032d061dd7605e0a0c2a36b399013`). Option selection and exact-text acceptance are distinct. No classification, frontmatter, gate, fixture, agent-permission, or arc42 permission-invariant implementation is authorized by this record alone. Implementation requires a separate groomed issue and reviewed PR.

## Consequences

- **Positive:** both stages of the formal-review workflow are removed from all five OAuth agents; formal review remains with the independent `@devfpittelo` identity. Classification, frontmatter, gate resolution, specifications, and architecture can be aligned to the same authority model, reducing Tampering, Repudiation, and Elevation-of-Privilege exposure.
- **Positive:** unrelated OAuth reads/writes, identities, scopes, board transitions, release rules, and the dedicated reviewer channel remain unchanged. The decision is narrowly scoped to `add_comment_to_pending_review` and `pull_request_review_write`.
- **Negative:** OAuth agents lose the ability to create pending-review comments or submit formal reviews. Any future exception requires a new explicit decision rather than an informal workaround.
- **Negative:** five agent specifications, the classification table, gate-9 policy/probes/fixtures, and current architecture records require coordinated updates. D4 is narrowed, creating review and documentation cost. Existing GitHub self-approval restrictions remain useful but do not eliminate every review-integrity threat.
- **Mitigations:** the implementation issue must update the classification and ordered denies after each OAuth allow; extend gate 9’s shared policy, representative resolver probes, and negative fixtures; prove **deny/deny for both tools for all five OAuth agents** and preserve **allow/allow for @code-reviewer** through `GITHUB_CODE_REVIEWER`; and retain unknown-tool fail-closed behavior.
- **Mitigations:** update the existing `2/11/14` shape assertion at `harness/config-validation/test_check_coach_exclusivity.py:1627-1637` to `4/13/16`, together with the corresponding current-control text at `docs/architecture/arc42/01-context-and-building-blocks.md:183` and `docs/architecture/arc42/03-cross-cutting-and-security.md:16,169,176`.
- **Mitigations:** update arc42/01 permission invariants and arc42/03 current controls/risks in the implementation PR, not in this decision-only PR. Add a dated MADR-0036 addendum linking to MADR-0039 without rewriting accepted history, and index MADR-0039 in `docs/adr/README.md` upon acceptance.
- **Mitigations:** require read-only before/after resolver evidence for every affected agent and both tools, independent @cyber-security review before specification finalization, formal @code-reviewer approval on the current head, and green CI/Deep Validation. Rollback must keep the decision and enforced state atomic: revert the implementation squash commit and then the earlier decision-record squash commit in reverse merge order, including MADR-0039, its `docs/adr/README.md` entry, and the MADR-0036 addendum, restoring the prior classification, agent frontmatter/denies, gate policy/probes/fixtures, specifications, and arc42 text. An implementation-only revert is not a valid rollback while MADR-0039 remains accepted.
- **Mitigations:** independent @cyber-security review returned **APPROVE** in #609 comment 7867774594, closing condition C1 with no remaining blocking design condition. That verdict and this atomic-rollback resolution are linked here and in #609 before any status change to `accepted`. The approved #608 documentation package, release-publication authority, and cyber-security label-owner procedure remain separate decisions.
