---
name: github-scrum-board
description: "GitHub SCRUM project management, sprint marker orchestration, issue schema templates, Definition of Done enforcement, and post-release board hygiene automation for @fpittelo repositories."
---

# GitHub SCRUM Board & Issue Management

This skill is the operational playbook for **`@scrum-master`** and **`@architect`** to manage sprints, groom backlogs, enforce the Definition of Done (DoD), and automate board hygiene across all GitHub repositories under **Frederic Pitteloud (@fpittelo)**.

---

## 1. GitHub SCRUM Cadence & Structure

- **Sprint Length:** 2-week nominal iterations.
- **Demand-Driven Cadence (PO decision A, 2026-10-04, #216):** Sprints execute on demand (often same-day). The date windows in milestone titles are **labels only, not planning commitments** — early/same-day execution is **conformant, not a deviation** (resolves the cadence-honesty flags carried in #201, #215, #216).
- **Sprint Membership — Sprint Marker Issue (MADR-0013):** Sprint scope is expressed by one **sprint-marker issue** per sprint (epic/sub-issue pattern, precedent #293), created and closed autonomously by `@scrum-master`. Sprint membership is the set of issues sub-scoped to the marker; no milestone is required to groom, queue, dispatch, or close work.
- **Milestones Are Historical Records (MADR-0013):** Milestones are **never SSOT and never a dependency** — agents cannot manage them (upstream `github-mcp-server` exposes no milestone CRUD). Standing rule: **new issues never receive a milestone**; existing closed issues retain their historical milestone as history.
- **Planning Board (retired — MADR-0022, #400):** the **`HOME Squad Planning`** Projects v2 board and its `GITHUB_PROJECTS` MCP server are **RETIRED**. The **execution SSOT is the five `status::*` issue labels + sprint-marker sub-issues** — every board transition (groom, dispatch, review, close) is driven by and verified against issue labels alone. No Projects v2 field writes are possible or expected (no server, no PAT, no namespace); sprint-marker issues remain the execution/DoD/closeout record.
- **Issue Execution:** Sequential issue-by-issue handoff into `main` (the trunk) via squash merge (MADR-0017).

---

## 2. Standard Label Taxonomy

Every repository maintains this standardized label schema:

| Category | Label Name | Color | Purpose |
| :--- | :--- | :--- | :--- |
| **Type** | `type::story` | `#0E8A16` | User story delivering user/athlete value |
| | `type::task` | `#1D76DB` | Technical task or implementation sub-task |
| | `type::bug` | `#D93F0B` | Defect or regression requiring a fix |
| | `type::spike` | `#5319E7` | Architectural research or feasibility study |
| **Status** | `status::backlog` | `#CCCCCC` | Raw, ungroomed item — not yet specified |
| | `status::ready` | `#0E8A16` | Groomed: ACs written, dependencies closed, pickable |
| | `status::in-progress`| `#FBCA04` | Actively being developed on a feature branch |
| | `status::review` | `#006B75` | PR opened targeting `main`, pending review |
| | `status::done` | `#0E8A16` | Merged into `main`, DoD verified, issue closed |
| **Agent** | `agent::architect` | `#BFD4F2` | Solution architecture, ADRs, backlog grooming |
| | `agent::scrum-master`| `#F9D0C4` | Sprint marker management, DoD audit, board hygiene |
| | `agent::developer` | `#C2E0C6` | Python/FastMCP implementation with TDD |
| | `agent::code-reviewer`| `#FEF2C0` | Read-only PR inspection and quality gate |
| | `agent::devops` | `#D4C5F9` | CI/CD workflows, Docker, release tagging & publishing |
| | `agent::cyber-security`| `#FFC0CB`| Threat modeling, vulnerability scanning |
| **Blockers**| `blocker::active` | `#B60205` | Blocked item (e.g. 3-attempt circuit breaker triggered) |
| **Severity**| `severity::critical` | `#B60205` | CVSS 9.0-10.0 blocker |
| | `severity::high` | `#D93F0B` | CVSS 7.0-8.9 |
| | `severity::medium` | `#FBCA04` | CVSS 4.0-6.9 |
| | `severity::low` | `#0E8A16` | CVSS 0.1-3.9 |

**Workflow state SSOT (MADR-0013):** the five `status::*` labels above are the authoritative board state, applied in order `status::backlog` → `status::ready` → `status::in-progress` → `status::review` → `status::done`. `status::todo` is **retired** — do not apply it to new or existing issues; sweep any reappearance during board hygiene.

### Canonical Transition Ownership (SSOT for all operational documents)

This table is the **canonical operational transition contract**; `home-governance`, the agent specifications, and arc42 §1.1 must match it. Each transition has **exactly one owner** — no document may assign the same transition to another actor.

| From → To | Sole owner | Condition |
| :--- | :--- | :--- |
| `status::ready` → `status::in-progress` | `@scrum-master` | Deterministic dispatch order (below) and WIP=1 hold (no other `status::in-progress` in the sprint). |
| `status::in-progress` → `status::review` | PR author (`@developer` / `@devops`) | PR targets `main` **and** the required CI is green. |
| Formal review decision (`APPROVE` / `REQUEST_CHANGES`) | `@code-reviewer` | Records the decision only — never writes labels, never merges, never closes. |
| `status::review` → `status::in-progress` (rework) | PR author (`@developer` / `@devops`) | Only after a **genuine formal `REQUEST_CHANGES`** on this issue's PR — the **same issue in the same sprint**: continuation of the existing dispatch, never a new `status::ready` selection. `@code-reviewer` still never writes labels. |
| Squash merge into `main` | PR author (`@developer` / `@devops`) | Only after `@code-reviewer` formal `APPROVE` covering the **current PR head** **and** green CI. The author **does not** set `status::done`. |
| `status::review` → `status::done` + issue close | `@scrum-master` | All five DoD criteria verified (including exact-SHA Deep Validation) **and** the closing summary comment exists. |

The five-state taxonomy gains **no new status**: a merged issue awaiting asynchronous Deep Validation (or any other outstanding DoD evidence) **remains `status::review`** until `@scrum-master` closes it out.

**Native `Resolves` auto-close is not a transition (#654):** GitHub's automatic close on merge is state plumbing — neither a board transition nor a closeout; the standard first closeout step is `@scrum-master`'s state-only reopen with labels unchanged and native planning status restored to `In review` (see §5).

**Rework is a continuation, not a new dispatch (#550, MADR-0013 clarification):** after a formal `REQUEST_CHANGES` the issue keeps the sprint's single **WIP=1** slot — `@scrum-master` dispatches no replacement child and no issue returns to `status::ready`. The author returns `status::in-progress` → `status::review` only when the PR still targets `main` **and** required CI is green on the **current head**, and requests re-review; the squash merge then requires a genuine formal `APPROVE` covering that current head.

### Deterministic Dispatch Order

When selecting the next issue, `@scrum-master` dispatches **the first open `status::ready` child in the active sprint marker's explicit sub-issue order**. Ascending issue number is used **only as a tie-breaker** when the marker has no explicit order. Never query an unscoped repository-wide `status::ready` list — the active sprint marker's sub-issues are the selection universe (MADR-0013).

### Asynchronous DV & WIP=1 (MADR-0028, executable form)

- **WIP=1:** at most **one** issue is `status::in-progress` **per sprint** (sprint marker issue) at any time; a blocked sprint child (`status::in-progress` + `blocker::active`) may coexist with **one** PO-approved non-member prerequisite in `status::in-progress` under the strict eligibility (a)–(f) of **MADR-0045** — the sprint's WIP=1 slot remains with the blocked child and the exception never authorizes a release-gate bypass, production change, or cutover.
- **Async verification:** DoD verification of Deep Validation reads the durable deletion-evident `deep-validation` commit status on the merge commit; closeout does **not** wait for a fresh DV run.
- **Next dispatch while pending:** the next `status::ready` issue **may** dispatch while a merged predecessor still awaits asynchronous DV, **provided trunk DV is not red** (the predecessor remains `status::review`).
- **Red trunk DV:** a red `deep-validation` status on trunk **pauses all new dispatches (fail-closed)** until green.
- **No early done/close:** no issue becomes `status::done` or closes until **all five DoD criteria**, including exact-SHA DV green and the closing summary, are satisfied.

---

## 3. GitHub Issue Specification Templates

**Pre-create duplicate check (all issues, including sprint markers):** before creating an issue, search existing issues for the exact normalized title or a stable marker; inspect likely matches and reuse the existing issue rather than create a duplicate. If the search is inconclusive, fall back to a bounded or paginated issue list using the bounded-read guidance in §5 — a limit or first page is never complete evidence — then fresh-read the created issue to verify it.

### A. User Story / Feature Template (`type::story`)
```markdown
## 🎯 Goal & Motivation
As a [user/athlete], I want to [action] so that [expected outcome/value].

## 🏗️ Architectural Specification
- **Component:** `src/<service>_mcp/...`
- **ArchiMate Reference:** Application Component -> Capability
- **Design Overview:** [Brief description of interfaces, models, and contracts]

## 📋 Acceptance Criteria
- [ ] AC1: [Explicit functional condition with expected inputs/outputs]
- [ ] AC2: [Schema validation and error handling requirement]
- [ ] AC3: [100% test coverage with zero warnings (`pytest -W error`)]

## 🔒 Security & Privacy (Swiss nLPD)
- [ ] Zero secrets logged or hardcoded.
- [ ] Biometric/personal data stored locally with encryption.
```

### B. Technical Task Template (`type::task`)
```markdown
## 🛠️ Technical Objective
[Precise description of code, refactoring, container, or CI/CD change required]

## 📋 Acceptance Criteria
- [ ] AC1: [Specific implementation requirement]
- [ ] AC2: [Zero-warning pre-flight gate passes locally]
- [ ] AC3: [CI pipeline completes with 0 warnings, 0 failures]
```

---

## 4. Pull Request Protocol & Commit Hygiene

- **Branch Naming:** `feature/<issue-#>-<slug>`, `fix/<issue-#>-<slug>`, `chore/<issue-#>-<slug>` branched from `main` (the trunk — MADR-0017).
- **PR Target:** Must ONLY target `main`.
- **PR Description:** Must reference issue: `Resolves #<issue-#>`.
- **Squash Merge Title:** `feat(<scope>): <description> (#<pr_number>)` or `fix(<scope>): <description> (#<pr_number>)`.
- **Commit Body:**
  ```text
  Resolves #<issue_number>

  Reviewed-by: @code-reviewer
  ```

---

## 5. DoD Closeout Comment Template

Once a squash merge into `main` is complete, **`@scrum-master`** — and only `@scrum-master` — verifies the five DoD criteria, posts this closing comment, applies `status::done`, and closes the issue. The PR author leaves the issue at `status::review`.

```markdown
### 🏁 Definition of Done (DoD) Verification Summary

- [x] **Acceptance Criteria:** All acceptance criteria fulfilled and verified against test suite.
- [x] **Branching & Merge:** Feature branch squash-merged into `main` via PR #<PR_NUMBER>.
- [x] **CI Pipeline & Deep Validation:** CI 100% clean GitHub Actions run (0 warnings, 0 failures) **and Deep Validation green on the exact trunk head** — verified from the durable deletion-evident `deep-validation` commit status on the merge commit (context `deep-validation`; the status is the run-anchored record for that exact sha, #449). Read it from the report-only `dod-closeout` signal line and the durable status via GitHub read tooling — **never via `gh api`**, which is root-denied for every agent (MADR-0022 C5). **Async (MADR-0028, `accepted` — PO sign-off #464 comment 6895137568):** a merged issue awaiting this evidence **remains `status::review`**; this verification does **not** block the next dispatch, provided trunk DV is not red — a RED DV on trunk **pauses all new dispatches (fail-closed)** until green; the release gate (Rule 5 pre-tag) still requires DV green on the exact tagged sha. Provenance: the Sprint 29 retro addendum #440 (closeout gated on CI Pipeline only missed 8 consecutive red DV heads while the leak sat in history — #448/#449; the commitment is amended by MADR-0028, not silently weakened).
- [x] **Code Review:** Formal `APPROVE` decision documented by `@code-reviewer`.
- [x] **Traceability:** PR and commits linked to Issue #<ISSUE_NUMBER>.

**Status:** Completed and verified. Issue closed.
```

**Native `Resolves` auto-close — standard first closeout step:** the native `Resolves #<n>` linkage (§4) is load-bearing for traceability, so the issue auto-close is **expected on every merged PR**; it closes the issue (state closed, planning status `Done`, labels untouched) **before** DoD verification and **is not a valid closeout**. `@scrum-master`'s standard first post-merge step is a **state-only** reopen with labels untouched and restore of the native planning status to **In review**; the issue then parks at `status::review` — it does **not** consume the WIP slot and does **not** pause dispatch (only a red trunk DV does, MADR-0028). `state_reason: completed` is written **only** at the `@scrum-master` closeout after all five DoD criteria and the closing summary exist, when `@scrum-master` applies `status::done` and closes the issue.

### Automated Closeout Signal (#481)

On every squash merge into `main`, the report-only `dod-closeout` workflow (`.github/workflows/dod-closeout.yml`) re-verifies the five machine-derivable DoD facts on the pushed trunk sha — squash merge into `main`, CI Pipeline check runs green, the durable `deep-validation` commit status green (bounded window; a not-yet-published status renders `pending`, never failure — MADR-0028), the formal `APPROVE` by the genuine `@devfpittelo` identity (login AND id, #423 parity), and the native issue↔PR closing linkage — and posts/updates **one machine-derived line** on the linked issue (hidden marker, at most one comment per issue):

- **Green signal (✅):** all five facts verified — `@scrum-master` posts the closing-summary template above, applies `status::done`, and closes the issue. The signal does not replace criterion 5 (the closing summary) and is **never the DoD gate**: it is a signal that does not close the DoD gate.
- **Failure / `pending` / `unknown` signal (⚠️):** an exception under the existing impediment protocol — verify the outstanding fact(s) manually before any close (the `deep-validation` commit status remains the DV verdict of record, MADR-0028); no issue may be closed on a non-green signal.
- The workflow is strictly report-only: it never closes issues, never writes labels/statuses/check runs and never blocks a merge or dispatch; the 5 DoD criteria are unchanged (`home-governance` §7 — SSOT).

### Pending-PO Closeout Precedent (#180, #181)

When a story's acceptance criteria are all fulfilled **except** a pending-PO one-click acceptance (e.g. a template flag toggle, a CI glance), **`@scrum-master`** must **close the issue** with an explicit `pending-PO` note referencing the one-click item (precedent: #180, #181), rather than holding the closeout (the #190 deviation).

**Guard:** this allowance must NOT weaken the 5-criteria DoD gate — a closeout genuinely lacking DoD evidence (no merged PR, no formal `@code-reviewer` `APPROVE`, failing CI) is still **rejected**.

### Bounded GitHub Reads & Board-Write Error Guidance

- **Schema-specific bounded reads (S1/S2/S5):** project only the fields needed while preserving identity and required evidence. S1 `GITHUB_OAUTH_list_issues` and S2 `GITHUB_OAUTH_search_issues` accept `fields` (e.g. `number`, `title`, `state`, `labels`) and `perPage`; S5 `GITHUB_OAUTH_list_pull_requests` accepts `fields` (e.g. `number`, `state`, `head`, `base`, `changed_files`) and `perPage`.
- **Bounds never weaken evidence:** dispatch keeps the active sprint marker's sub-issue scope and explicit order, labels/state, and WIP evidence — a repository-wide bounded list never replaces that selection universe; write verification's fresh read includes the field actually written; DoD keeps all five criteria (exact-trunk-head Deep Validation, genuine formal approval, traceability, closing summary) and partial/pending/unknown output never supports closure; PR/review keeps base, current `head.sha`, `changed_files`, complete diff/files, check runs, and formal review state/`commit_id` (formal review exclusively through the dedicated reviewer identity, never owner OAuth). A limit or first page is never complete evidence — narrow to the exact issue/PR/SHA or paginate until the required set is complete.

| Probe (paired single runs, #608) | Full bytes | Bounded bytes | Reduction | Identity/evidence check |
| :--- | ---: | ---: | ---: | :--- |
| S1 MCP `list_issues` | 45,956 | 1,045 | 97.7% | Same 5 issue numbers |
| S2 MCP `search_issues` | 52,355 | 1,646 | 96.9% | Same 5 issue numbers |
| S5 MCP `list_pull_requests` | 20,423 | 3,809 | 81.3% | Same 5 PR numbers and head SHAs |
| `gh issue list` (authorized @devops probe) | 59,797 | 834 | 98.6% | Same 10 issue identities |

Serialized/CLI bytes are not model tokens; latency is cache/network-sensitive and shows no consistent improvement; token format class was not observable; exact `gh pr list` fields and `--log-failed` behavior are not claimed. **Measured `gh issue list` recipe (read-only):**

```bash
gh issue list --repo <owner>/<repo> --state all --limit <N> \
  --json number,title,state,labels \
  --jq '.[] | "\(.number)\t\(.title)\t\(.state)\t\([.labels[].name] | join(","))"'
```

**Bounded `gh run` CI-triage recipes (read-only SSOT):** keep reads bounded with explicit fields, `--limit`, and a jq projection that retains run identity, workflow, status/conclusion, and failing-job/step evidence; `gh run view`/`watch` do not support fine-grained PATs (no `checks:read` permission). Sanitized logs never alone prove zero warnings or exact-SHA Deep Validation. Use `watch` only to await completion of the identified run, then confirm status/conclusion and failing-job/step evidence with the bounded `gh run view` projection. Role caveats stay in the agent specs: `@developer` is read-only (`list`/`view`/`watch`); `@devops` has `list`/`view` plus the CI-write carve-out.

```bash
gh run list --repo <owner>/<repo> --limit <N> \
  --json databaseId,workflowName,status,conclusion,headSha,displayTitle \
  --jq '.[] | "\(.databaseId)\t\(.workflowName)\t\(.status)/\(.conclusion)\t\(.headSha)\t\(.displayTitle)"'

gh run view <run-id> --repo <owner>/<repo> \
  --json databaseId,workflowName,headSha,status,conclusion,jobs \
  --jq '{id:.databaseId,workflow:.workflowName,sha:.headSha,status:.status,conclusion:.conclusion,jobs:[.jobs[]|{name:.name,status:.status,conclusion:.conclusion,failedSteps:[.steps[]|select(.conclusion=="failure")|{name:.name,conclusion:.conclusion}]}]}'

gh run watch <run-id> --repo <owner>/<repo> --interval <seconds> --exit-status
```

- **Board-write error index (redacted evidence required):**

| Symptom | Handling |
| :--- | :--- |
| Explicit schema/validation rejection | Retry once with the same operation and every required identifier/body field; still failing → verify-or-escalate. |
| Timeout, transport failure, authentication-pending response, silent field stripping, or any unclear outcome | Ambiguous: fresh-read before any retry or fallback (timeout precedence); inconclusive → stop and escalate. |
| Empty/stale label verification read | Re-check via a second read shape before repairing — see [Admin Guide §2.9](../../docs/Admin-and-User-Guide.md#29-troubleshooting). |

Replace tool arguments/logs with redacted evidence: tool name, operation, redacted arguments (identifiers only — never tokens, authorization links/codes, secrets, or sensitive payloads), sanitized error output, and fresh-read result. Escalate only through existing paths: `@scrum-master` Closeout-Fallback or `blocker::active` → `@architect` for MCP schema failures; other agents use their GitHub MCP Escalation Protocol. No new label owner, escalation channel, or rate-limit case is defined.

### MCP Write-Verification Pattern (verify-or-escalate)

- **Separated calls:** `GITHUB_OAUTH_issue_write` updates MUST use separated calls (state-only first, then labels-only); combined label+state+state_reason update calls are prohibited — a silent-failure mitigation codified by the #230 retrospective and #236, with the root cause remaining unconfirmed.
- **Fresh-read verification:** Every write MUST be verified with a fresh read before reporting success.
- **`parent_issue_number`:** valid on `create` only.
- **Timeout-then-verify (#576, MADR-0036):** after a first call that times out while waiting for the login, verify by a fresh read before any retry — the write may already have happened (this rule takes precedence over the retry-once wording below for the timeout case).
- **Verify-or-escalate (MADR-0013):** separated call → fresh read → only on an **explicit schema/validation rejection**, retry **once** with the same operation and every required identifier/body field (minimal never means incomplete) → still unconfirmed → flag `blocker::active` (where possible) and fall back to `@architect` under the Closeout-Fallback rule. Timeouts, transport failures, authentication-pending responses, silent field stripping, and every unclear outcome are **ambiguous**: fresh-read before any retry or fallback; if the read is inconclusive, stop and escalate — never blindly repeat the write. **No board state is reported done without a confirming read.**

### Closeout-Fallback

- **Fallback rule (#344):** If `@scrum-master` write tooling fails during DoD closeout, `@scrum-master` executes the fallback **autonomously** — the `gh` CLI fallback and remote branch deletion below are covered by its scoped bash allowlist (`agents/scrum-master.md`, #344: `gh issue *`, `gh pr *`, `git push origin --delete *`; everything else stays denied). Escalation to `@architect` remains ONLY for MCP-schema failures the fallback cannot solve (precedents: #230 retrospective and #236 codification; verified subagent label-drop repairs in #397).
- **Correct tool usage notes:**
  - `GITHUB_OAUTH_add_issue_comment` requires `owner`, `repo`, `issue_number`, and `body` — never combine with `comment_id`.
  - `GITHUB_OAUTH_issue_write` update takes only the changed fields — never `parent_issue_number` (create-only; see `agents/scrum-master.md` MCP Tool-Call Discipline, #304).
  - Remote branch deletion is a bash operation (`git push origin --delete <branch>`), not an MCP tool — **owned autonomously by `@scrum-master` since #344** (allowlist pattern `git push origin --delete *`), for merged feature-branch cleanup only.
  - All writes follow the MCP Write-Verification Pattern (separated calls + fresh-read verification).
- **Privileged fallback path (#304, proven 2026-10-13; owned autonomously by `@scrum-master` since #344):** when MCP write paths fail (schema rejection or silent field stripping), use the `gh` CLI with inline env injection — `GH_TOKEN="${GITHUB_PERSONAL_ACCESS_TOKEN}" gh <command>` (shell assignment, NOT the `env` command, which is denied as a root-tail wrapper prefix — MADR-0029, #475). Proven sufficient for issue labels (`gh issue edit`) and repo-wide verification (`gh issue list` / `gh pr list`). **Label-definition CRUD (`gh label create/delete`) is NOT covered by the `@scrum-master` bash allowlist** (`gh issue *`, `gh pr *`, `git push origin --delete *` only) — label-definition changes route to `@architect`/`@devops`, unless a future permission decision consciously extends the allowlist.
- **Label writes — permitted paths only (#304, #524):** `GITHUB_OAUTH_issue_write` separated calls plus fresh-read verification are the **primary** path (MCP Write-Verification Pattern above). `gh pr edit` is broken for label writes (#304) and `gh api *` is root-denied for every agent (MADR-0022 C5) — **never use `gh api` for closeout or label fallback**. The only documented CLI issue-label fallback is the permitted `gh issue edit` family, covered by the `@scrum-master` `gh issue *` allowlist: `gh issue edit <n> --add-label <label>` / `gh issue edit <n> --remove-label <label>`.

---

## 6. Post-Release Board Hygiene Protocol (Triggered on Release)

When all sprint deliverables are merged into `main` (the trunk) and the release is tagged under the single PO approval (MADR-0017 — no promotion PRs exist):

1. **Board Audit:** Verify all issues in the active sprint (sprint-marker issue) are closed with `status::done`.
2. **Clear Stale Labels:** Remove lingering `blocker::active` or intermediate status labels (including any reappearance of the retired `status::todo`).
3. **Close the Sprint Marker Issue with Lightweight Retro:** `@scrum-master` closes the sprint-marker issue autonomously (MADR-0013) — no milestone close is required or possible (milestones are historical records). The closing comment on the marker carries a **mandatory lightweight 3-bullet retrospective section** (#339):
   ```markdown
   ## 🔁 Sprint XX Retro (3 bullets)

   - **What went well:** <e.g. all issues merged green, zero blockers>
   - **Improvement opportunity:** <single biggest friction observed>
   - **Action for next sprint:** <one concrete process adjustment, or "none">
   ```
   A **standalone retrospective issue** (`type::spike`) is created ONLY when the sprint experienced a major incident or architectural pivot worth a dedicated record — it is no longer a default hygiene step (#339).
4. **Initialize Next Sprint:** Create the next **sprint-marker issue** (`Sprint XX+1`, epic/sub-issue pattern) and groom initial backlog items with `@architect` — new issues enter at `status::backlog` and are promoted to `status::ready` once groomed; **no milestone is created** (MADR-0013).
