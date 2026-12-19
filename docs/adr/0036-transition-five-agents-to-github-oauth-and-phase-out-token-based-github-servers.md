# MADR-0036: Transition five agents to GITHUB_OAUTH and phase out token-based GitHub servers

- **Status:** accepted
- **Date:** 2026-12-17
- **Deciders:** @fpittelo (Product Owner decisions D1–D6, 2026-12-17), @architect (author), @cyber-security (MADR-0008 review — **APPROVE-WITH-CONDITIONS**, 2026-12-17, conditions C1–C9, comment 7811202570)

## Context

MADR-0035 (#573) added the fourth GitHub MCP server `GITHUB_OAUTH` on the pinned `github-mcp-server` binary, allowed only to `@architect`. It authenticates through the binary's interactive OAuth login as the signed-in `@fpittelo` account, reaches organization repositories the static personal access token cannot (`kvasir-inc/koachy`), stores its token in memory only, and leaves the three token-based servers (`GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_SECURITY`) untouched.

On 2026-12-17 the Product Owner requested a safe, KIS/YAGNI transition of the whole squad to `GITHUB_OAUTH` and the phase-out of both token-based servers. The consensus of `@developer`, `@cyber-security`, `@scrum-master` and `@devops` is a two-step delivery with evidence between the steps:

- **Step 1 (this decision, #576): grant, enforce, prove.** Allow `GITHUB_OAUTH` to `@developer`, `@devops`, `@scrum-master` and `@cyber-security` (joining `@architect`), bound by an ordered per-agent tool deny table; update gate 9 and its regression suite; update the specifications/skills, arc42 and Admin guide; prove real writes through `GITHUB_OAUTH` while `GITHUB` stays enabled as the fallback.
- **Step 2 (separate issue, to be groomed once AC4 evidence exists): phase out.** Disable `GITHUB` (`enabled: false`, gate assertion, no `GITHUB_*: allow` rules, tracked removal trigger) and retire `GITHUB_SECURITY` (not convert it).

`GITHUB_CODE_REVIEWER` and the `@devfpittelo` separation-of-duties identity stay byte-identical, and `GITHUB_PERSONAL_ACCESS_TOKEN` stays because the `gh` CLI uses it for release publishing and the label fallback. No new token or environment variable is introduced.

## Decision Drivers

- **Evidence-based phase-out:** `GITHUB_OAUTH` has only been used by `@architect`; the board work must be proven through it before the fallback server is disabled.
- **Account-wide reach requires least privilege:** the OAuth grant reaches every repository and organization the account can reach, so each agent needs an explicit ordered tool deny table written after the namespace allow (last-match-wins).
- **Safety of the existing delivery chain:** the static-PAT server stays enabled in step 1 as a fallback; `GITHUB_SECURITY` is retired only in step 2; separation of duties (`GITHUB_CODE_REVIEWER`) is untouched.
- **Swiss nLPD:** no token file on disk, no secret or authorization link/code in the repository, issues, comments, pull requests or evidence.
- **KIS / YAGNI (#180):** one gate-9 shared table bound to the existing pinned inventory fixture, no new fixture, no new flag, no pin bump, no WORK-profile change.

## Considered Options

### Option 1: Two steps with evidence between them (chosen)

- Pros: grants and enforces the five-agent access in one reviewable change; proves real board, PR and label writes through `GITHUB_OAUTH` before disabling the fallback; keeps `GITHUB` as a rollback path throughout step 1.
- Cons: step 1 runs with two active credentials (`GITHUB` static PAT and account-wide `GITHUB_OAUTH`) for five agents; the conflict window is recorded as residual R5 and closed in step 2.

### Option 2: One step — grant, prove and disable `GITHUB` together

- Pros: no double-credential window.
- Cons: disables the only fallback before any real write through `GITHUB_OAUTH` by four agents has been observed; contradicts the consensus and the PO decision D5. Rejected.

### Option 3: Convert `GITHUB_SECURITY` to `GITHUB_OAUTH` instead of retiring it

- Pros: one server fewer.
- Cons: adds a second login per restart and a broader scope for a surface whose alert sources are disabled on HOME repositories (MADR-0022 addenda, #507). Rejected — PO decision D3: retire in step 2.

## Decision Outcome

Chosen option: **Option 1 — two steps with evidence between them**, because it delivers the five-agent grant with a machine-enforced deny table while preserving the fallback and separation of duties until real writes are proven.

### Credential model (five agents)

- **Identity and login.** `GITHUB_OAUTH` authenticates as `@fpittelo` through the embedded official OAuth application (`--oauth-scopes=repo,read:org`), no token configured, `environment` exactly `{"GITHUB_PERSONAL_ACCESS_TOKEN": ""}`. The access token stays in the server process memory only. Every restart of the OpenCode background service requires a fresh browser login.
- **Allowed agents.** `architect`, `developer`, `devops`, `scrum-master`, `cyber-security`. `coach` and `code-reviewer` keep an explicit `GITHUB_OAUTH_*: deny`. In all five allow files the `GITHUB_OAUTH_*: allow` rule is written **after** `GITHUB_*: allow` (last-match-wins).
- **Ordered tool deny table (PO decision D4 — final).** Written after the `GITHUB_OAUTH_*: allow` rule:

  | Agent | Denied `GITHUB_OAUTH_<tool>` |
  | :--- | :--- |
  | `architect`, `developer`, `devops` | `create_repository`, `fork_repository` |
  | `scrum-master` | `merge_pull_request`, `create_pull_request`, `update_pull_request`, `update_pull_request_branch`, `add_reply_to_pull_request_comment`, `push_files`, `create_or_update_file`, `delete_file`, `create_branch`, `create_repository`, `fork_repository` |
  | `cyber-security` | the same eleven tools plus `issue_write`, `sub_issue_write` |

- **Machine control (gate 9, `check_coach_exclusivity.py` + Tier B suite).** `NAMESPACE_POLICIES["GITHUB_OAUTH"]` allows the five agents; the single shared `GITHUB_OAUTH_DENY_TOOLS` table (2 / 11 / 13) drives `REQUIRED_DENY_POLICIES` and the pattern-drift exemptions, is bound by name to the committed v2.2.0 tool inventory fixture (`reviewer-tool-inventory.json`), and is asserted ordered after the namespace allow. The gate checks that `GITHUB_OAUTH_*`, `GITHUB_CODE_REVIEWER_*` and `GITHUB_SECURITY_*` follow `GITHUB_*` in every agent file that carries both rules, resolves representative tool IDs of all four GitHub namespaces per agent by last-match-wins, and keeps negative fixtures for each mutation (missing/wrong/reordered deny, deny before allow, deny on the wrong agent, unknown or typo'd tool name, inventory mismatch, reordered namespace rule). The existing `GITHUB_OAUTH` argv/environment pins and the four-server fixture are unchanged.
- **Specifications and skills.** Tool names an agent is told to call are `GITHUB_OAUTH_<tool>` in the five agent specs and `skills/github-scrum-board/SKILL.md` (historical decision records are not edited). The four newly allowed specs carry the authorization-link/code no-leak rule (mirroring `agents/architect.md`): an authorization link or code received in a tool response is never copied into the conversation, an issue, a comment, a pull request, or evidence. All five OAuth-enabled specs and the scrum-board skill carry the timeout-then-verify rule: after a first call that times out while waiting for the login, verify by a fresh read before any retry — the write may already have happened. Both timeout values are documented: the binary waits up to five minutes for the login while the OpenCode client timeout stays one minute (PO decision D6), so the call can fail at the client timeout while the login is still pending server-side — hence the fresh read before retry.

### Residuals (required by the @cyber-security verdict C1–C9)

| ID | Residual | Disposition / mitigation |
| :--- | :--- | :--- |
| **R1** | Account-wide write-capable `repo` grant across every repository and organization the signed-in account can reach, including `kvasir-inc`, now for **five agents** (PO determination 2026-12-17: `kvasir-inc` is HOME data — no boundary exception). | Accepted (PO D1, D4); bounded by the ordered tool deny table (2 / 11 / 13) after the namespace allow; gate 9 pins table, order and last-match-wins resolution; `agents/architect.md` C4a row updated to five agents. |
| **R2** | Per-process interactive-login availability for five agents: restart re-login, one-minute client timeout vs five-minute binary auth timeout, 401 after revocation, organization approval/SAML, headless unsupported; `GITHUB` stays enabled in step 1 and `gh` CLI remains as fallback. | Accepted (PO D6); Admin guide §2.6 documents login, timeout, timeout-path fresh read and revocation; timeout-then-verify rule in all five specs and the scrum-board skill. |
| **R3** | In-memory token / same-UID process memory exposure (RR1 class), now for five agents; no token file on disk. | Accepted; no token file; per-process login; revocation runbook in the Admin guide; C4c row updated to five agents. |
| **R4** | WORK-pane visibility of `GITHUB_OAUTH` widened from 1 to 5 agents until the WORK profile on the HOME machine is removed (PO decision D2 — removal is a separate issue, to be opened; visibility unchanged until then, no WORK-side override before merge); C4d row updated. | Accepted (PO D2); follow-up issue to be opened; Admin guide warning retained. |
| **R5** | Step-1 double-credential window: static-PAT `GITHUB` and account-wide `GITHUB_OAUTH` are both allowed for five agents; step-2 flip-back risk once `GITHUB` is disabled-but-present. | Accepted (PO D5); step 2 adds the gate `enabled: false` assertion and a tracked removal trigger for the disabled `GITHUB` entry; step 1 closes when AC4 evidence exists. |
| **R6** | Organization-resource token capabilities beyond the 46-tool binary inventory (settings, webhooks, deploy keys, invitations) reachable with the `repo` scope — **INFERRED** from GitHub scope semantics, not probed live. | Accepted residual; deny table bounds the binary tool surface; recorded here and in arc42 §3. |
| **R7** | The tool deny set is a version-bound v2.2.0 enumeration; a pin bump, flag change or toolset change could compose a new write tool. | Re-open trigger on any pin bump, flag change or toolset change; deny names bound to the committed v2.2.0 inventory fixture (fail-closed on typo/unknown); gate 9 runs Tier A on every push. |
| **R8** | `GITHUB_SECURITY` remains present and enabled in step 1, with disabled alert sources; retirement is step 2 (PO decision D3 — retire, not convert). | Step-2 scope removes server entry, root deny rule, agent rules, gate policy/fixture entry, identity probe; re-provision route (read-only `gh api` allowlist or fine-grained app) recorded for a future need. |
| **R9** | Authorization-URL tool-response fallback: if the last-resort channel is used, the authorization URL enters the model context and local session transcript. | No-leak rule in all five OAuth-enabled specs and Admin guide; evidence records login names, scope names and call status only; fallback stays a recorded residual. |
| **R10** | Silent static-PAT fallback if the empty `GITHUB_PERSONAL_ACCESS_TOKEN` override is removed; public embedded client secret / PKCE-only control; separation of duties unchanged. | Gate 9 is the fail-closed control for the one-key empty-override environment and exact argv (unchanged from MADR-0035 C4b/C4f); `GITHUB_CODE_REVIEWER` byte-identical. |
| **R11** | Pre-existing `@scrum-master` bash allowlist `gh pr *` still permits `gh pr merge` under the static PAT despite the `GITHUB_OAUTH_merge_pull_request` tool deny. | Unchanged, out of scope for #576, recorded here (predates this issue); the new tool deny bounds the MCP surface only. |
| **UNVERIFIED** | Long-session token expiry/refresh behaviour on pinned v2.2.0 (8-hour access token, 6-month refresh, silent mid-session refresh) — not measured. | Recorded as UNVERIFIED; the timeout/re-login path is the accepted fallback until an operator measurement is recorded. |

### Step-2 phase-out scope (inherited by the next issue; not part of #576)

Disable `GITHUB` (`enabled: false`, gate assertion; replace `GITHUB_*: allow` with deny, then remove both with the server entry); retire `GITHUB_SECURITY` (server entry, root deny rule, agent rules, gate policy constant, gate check function, servers fixture entry, dedicated absence assertion that fails if any `GITHUB_SECURITY` server or `GITHUB_SECURITY_*` key is re-added); assert no agent file carries a `GITHUB_*: allow` rule; negative fixtures for each mutation; adapt `harness/probes/verify-github-identities.py`, `test_github_identity_probe.py` and the Admin guide §2.3 table; record the removal trigger for the disabled `GITHUB` entry (PO decision D5 — PAT retained for `gh`).

## Consequences

- **Positive:** five agents can use the OAuth server for board, PR and label work under a machine-enforced, inventory-bound deny table; the static-PAT server stays as a fallback during step 1; specification, skill, arc42 and Admin-guide documentation match the five-agent access; the security review conditions C1–C9 are recorded and traceable.
- **Negative:** the account-wide `repo` reach and the WORK-pane visibility now apply to five agents; every background-service restart requires a fresh login per process (up to five-minute binary wait vs one-minute client timeout); step 1 runs two active credentials; the deny table is a v2.2.0 enumeration; long-session token expiry/refresh remains unverified.
- **Mitigations:** ordered tool deny table in one gate-9 shared table bound to the pinned inventory; rule-order and last-match-wins resolution assertions; authorization-link and timeout-then-verify rules in the five specs and skill; step-2 gate assertions and removal trigger; no new token or environment variable.

## Security Review (MADR-0008)

`@cyber-security` verdict **APPROVE-WITH-CONDITIONS** (2026-12-17, comment 7811202570), conditions C1–C9 folded into #576: C1 `kvasir-inc` determination and five-agent reach (R1); C2 WORK-pane 1→5 residual and follow-up reference (R4); C3 `GITHUB_SECURITY_*` rule-order check + fixture; C4 gate-9 shared deny table bound to v2.2.0 inventory, last-match-wins resolution, negative fixtures, 2/11/13 table; C5 step-2 scope assertions and D5 record; C6 no-leak wording including pull requests and skill coverage; C7 timeout-then-verify rule for all five OAuth-enabled writers; C8 timeout documentation reconciliation and UNVERIFIED expiry/refresh; C9 required residual rows R1–R11 plus the UNVERIFIED row.

## Addendum — 2026-12-18 (#581, MADR-0037 step 2 delivered)

Step 2 of this decision is delivered by **MADR-0037** (#581): `GITHUB` is disabled-but-present (`enabled: false`, gate-pinned; command/environment unchanged) and every `GITHUB_*` allow became `GITHUB_*: deny` in the seven agents — rollback is a full revert of the #581 squash commit, not an enabled flip; `GITHUB_SECURITY` is retired with a prefix absence assertion; the fixture is the three-entry set (GITHUB, GITHUB_CODE_REVIEWER, GITHUB_OAUTH); the identity probe keeps the owner PAT and `GITHUB_CODE_REVIEWER` only. The phase-out residuals are updated/closed in MADR-0037: R5 (double-credential window closed, removal trigger recorded), R2 (single credential model, no MCP fallback), R8 (security-alert capability retired, decision-gated re-provisioning route), new R12 (no standing identity probe for the in-memory OAuth token), and the UNVERIFIED long-session token row carried forward. The accepted text above is unchanged.

## Addendum — 2026-12-18 (Product Owner confirmation, #595 and #596)

On 2026-12-18 the Product Owner confirmed that the WORK profile is no longer installed on the HOME machine, that its files including its secrets file are fully removed, and that the WORK configuration is not in use on any machine (records on #595 and #596). Only the HOME profile is installed on the HOME machine.

Effect on residual R4 (WORK-pane visibility of `GITHUB_OAUTH`): **dormant on the HOME machine, not closed**. The path does not exist there; the acceptance of the Product Owner (decision D2, recorded above) stands; the controls (root deny, five-agent allow, explicit deny for the two other agents, ordered tool deny table) are unchanged; and the removal of the WORK secrets file is **not** a mitigation of R4. R4 becomes active again if a WORK profile, or any other second profile merged over the HOME base layer, is installed on a machine that uses the HOME configuration as base layer. No accepted risk is withdrawn. The decision text and the addendum above are unchanged.

## Addendum — 2026-12-19 (#609, MADR-0039 accepted)

@fpittelo selected **Option A — preserve independent reviewer SoD** in #609 comment 7867691064 and accepted the exact MADR-0039 text and controlled documentation-only exception in #609 comment 7867796113. MADR-0039 narrows decision D4 **only** for `add_comment_to_pending_review` and `pull_request_review_write`: all five GITHUB_OAUTH agents must deny both tools, while formal review remains exclusively with @devfpittelo through GITHUB_CODE_REVIEWER. Independent @cyber-security review returned **APPROVE** with C1 closed in #609 comment 7867774594.

Implementation requires a separate groomed issue and reviewed PR covering classification, ordered agent denies, the gate-9 `2/11/14` → `4/13/16` shape assertion, resolver probes/fixtures, specifications, and arc42 current controls. Rollback must be atomic across the implementation and earlier decision-record squash commits in reverse merge order, including MADR-0039, its index entry, and this addendum. This addendum enacts no permission or classification change; the accepted text above is unchanged.
