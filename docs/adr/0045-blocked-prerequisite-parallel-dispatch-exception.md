# MADR-0045: Blocked-prerequisite parallel-dispatch exception to sprint-scoped WIP=1

- **Status:** accepted
- **Date:** 2026-12-24
- **Deciders:** @architect (author), @scrum-master (grooming consensus), @developer (grooming consensus), @fpittelo (Product Owner — exact-text acceptance conveyed 2026-12-25 with the Sprint 73 release approval)

## Context

`status::ready` → `status::in-progress` requires "no other `status::in-progress` **in the sprint**" (`github-scrum-board` §2 canonical table) — the sprint is the WIP scope. However the prose in `github-scrum-board` §2 (`Asynchronous DV & WIP=1`: *at most one issue is `status::in-progress` at any time*) reads repo-wide and self-deadlocks when a sprint's only child is blocked: during coach-web Sprint 46, #517 (sole sprint child) was `status::in-progress` + `blocker::active` (CI red from pre-existing environment drift) and could not move to `status::review` (Rule 4) or back to `status::ready`; the fix required a PO-approved non-member maintenance prerequisite (#525, PR #526) to land on `main`. @scrum-master resolved the scoping so the non-member prerequisite could dispatch in parallel without entering the marker order or displacing the sprint's WIP=1 slot (coach-web #525 comment 7991595357; marker record #518 comment 7991595381; Sprint 46 retro #518 comment 7994311255). This record codifies that reading portfolio-wide.

## Decision Drivers

- **No self-deadlock:** the sprint-scoped WIP=1 rule must not deadlock when a blocked child cannot leave `status::in-progress`.
- **WIP=1 preserved:** the sprint still holds exactly one WIP slot — the blocked child keeps it.
- **Fail-closed safety:** the exception never authorizes a release-gate bypass, production change, or cutover.

## Considered Options

### Option 1: Strict repo-wide WIP=1 ("at most one status::in-progress at any time") — rejected

- Pros: simplest literal reading.
- Cons: self-deadlocking — the blocked item cannot leave `status::in-progress` and the prerequisite cannot enter it; no canonical exit exists.

### Option 2: Sprint-scoped WIP=1 plus a narrow blocked-prerequisite exception (chosen)

- Pros: preserves the issue-by-issue loop (one slot per sprint, held by the blocked child) while giving a canonical, bounded unblock path.
- Cons: one bounded case where two issues are `status::in-progress`; mitigated by strict eligibility (a)–(f).

## Decision Outcome

Chosen option: Option 2. **Definition:** a blocked sprint child (`status::in-progress` + `blocker::active`) may coexist with **one** non-member prerequisite in `status::in-progress` only when ALL eligibility holds: (a) the prerequisite is **PO-approved** and strictly required to unblock the sprint child (e.g. CI / Rule 4 restoration); (b) it is explicitly **non-member** — not attached to the sprint marker; no marker/order change, no milestone; (c) no other non-blocked issue is `status::in-progress` anywhere; (d) rationale is recorded on both issues (dispatch comment + marker record); (e) the sprint's WIP=1 slot remains with the blocked child; (f) the exception never authorizes a release-gate bypass, production change, or cutover.

**SSOT sync:** the `github-scrum-board` §2 canonical table is already sprint-scoped; its `Asynchronous DV & WIP=1` bullet is rewritten sprint-scoped with a pointer to this exception; `home-governance` §6 and `agents/scrum-master.md` (`Sequential Execution Rule`) gain a matching pointer. The rejected stricter repo-wide reading is recorded above.

## Consequences

- **Positive:** a blocked sprint child has a canonical, bounded unblock path without a WIP=1 deadlock; the sprint-scoped reading is consistent across the governance SSOT and agent prompt.
- **Negative:** in the narrow blocked case two issues are `status::in-progress`; an exception must be judged and recorded.
- **Mitigations:** strict eligibility clauses (a)–(f), rationale recorded on both issues, and the sprint WIP=1 slot remains with the blocked child; no release-gate or production authority is granted.

**Product Owner acceptance path (`madr-adr` §4).** Authored as `Status: proposed`. On `@fpittelo` exact-text acceptance: set `Status: accepted`, add the index row in `docs/adr/README.md` (as a follow-up, mirroring MADR-0044), and keep this decision text verbatim.
