# MADR-0037: Disable GITHUB and retire GITHUB_SECURITY

- **Status:** accepted
- **Date:** 2026-12-18
- **Deciders:** @fpittelo (Product Owner decisions D1–D6 recorded on #576, 2026-12-17; step-2 approval 2026-12-18), @architect (author), @cyber-security (MADR-0008 review — **APPROVE-WITH-CONDITIONS**, 2026-12-18, conditions C1–C7, comment 7833898390)

## Context

Step 1 (#576, MADR-0036) granted `GITHUB_OAUTH` to five agents (`architect`, `cyber-security`, `developer`, `devops`, `scrum-master`) under an ordered per-agent tool deny table and proved real board, pull-request and label writes through the OAuth server. The token-based `GITHUB` server stayed enabled as the fallback, and `GITHUB_SECURITY` stayed declared as a `--read-only` security-alert server allowed only to `@cyber-security`.

The Product Owner decisions already recorded on 2026-12-17 are binding: `GITHUB_SECURITY` is retired, not converted; the personal access token variable stays (the `gh` CLI still uses it for release publishing and the label fallback, and the disabled `GITHUB` entry keeps its environment); the availability dependency (one interactive login per start of the OpenCode background service) is accepted; `kvasir-inc` is HOME data. The `@cyber-security` audit of 2026-12-08 (#507) showed the security-alert surface was dormant: 0 of 3 toolsets had a live data source on HOME repositories (secret scanning and Dependabot alerts disabled, no CodeQL workflow; every probe returned 403).

The consensus of `@developer`, `@cyber-security`, `@scrum-master` and `@devops` on the step-2 scope, the issue #581 technical specification and the `@cyber-security` verdict **APPROVE-WITH-CONDITIONS** (2026-12-18, conditions C1–C7 folded into #581) define the change. `GITHUB_OAUTH` (command, scopes, empty token override, tool deny table), `GITHUB_CODE_REVIEWER` (own token and `@devfpittelo` identity) and the pinned binary are unchanged.

## Decision Drivers

- **One credential model for board work:** close the step-1 double-credential window so board MCP work depends on the OAuth-authenticated server only, while preserving the `@devfpittelo` reviewer identity.
- **Rollback safety:** keep `GITHUB` as a disabled-but-present entry that the gate pins with `enabled` exactly `false`, and make rollback a full revert through the trunk lifecycle — not a single config flip.
- **Least privilege / proportion:** a dormant security-alert surface with disabled data sources is retired rather than converted (no second login, no broader scope), with a prefix-based absence assertion that prevents silent re-entry.
- **Swiss nLPD:** the PAT stays exported for the `gh` CLI and the disabled entry; no token, authorization link or code appears in the repository, issues, comments, pull requests or evidence.
- **KIS / YAGNI (#180):** the smallest configuration, gate, probe and documentation delta; no new fixture, no new flag, no pin bump, no WORK-profile change, no removal of the rollback entry.

## Considered Options

### Option 1: Disable `GITHUB` (keep the entry), replace the `GITHUB_*` allows with deny, retire `GITHUB_SECURITY`, reduce the probe (chosen)

- Pros: closes the double-credential window while keeping a gate-pinned rollback entry; two independent fail-closed layers (gate `enabled: false` assertion plus agent-level `GITHUB_*: deny`); `GITHUB_SECURITY` retirement is complete and asserted by prefix; `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` stay unchanged; minimal diff.
- Cons: the disabled `GITHUB` entry still carries `{env:GITHUB_PERSONAL_ACCESS_TOKEN}` — one configuration edit away from a static-token server; there is no MCP fallback while the OAuth login is pending; the security-alert capability is absent.

### Option 2: Remove the `GITHUB` entry and the `GITHUB_*` deny rules now

- Pros: no disabled static-token entry.
- Cons: removes the rollback path before the Product Owner declares the transition complete; contradicts the agreed step-2 scope and would require a separate removal decision and gate update. Rejected — out of scope.

### Option 3: Convert `GITHUB_SECURITY` to `GITHUB_OAUTH` instead of retiring it

- Pros: one server family fewer.
- Cons: adds a second interactive login per restart and a broader scope for a dormant surface whose alert sources are disabled (audit 2026-12-08). Rejected — Product Owner decision D3.

### Option 4: Treat flipping `GITHUB.enabled` to `true` as the rollback

- Pros: no revert needed.
- Cons: gate 9 fails on `enabled: true`, and every agent keeps `GITHUB_*: deny`, so a flip restores no access. Rejected — rollback is a full revert of the #581 squash commit.

## Decision Outcome

Chosen option: **Option 1 — disable `GITHUB`, keep it as the gate-pinned rollback entry, replace every `GITHUB_*` allow with deny, retire `GITHUB_SECURITY`**, because it closes the double-credential window with two fail-closed layers, preserves a full-revert rollback path, and retires a dormant surface proportionately.

### Configuration and machine control

- **`opencode.jsonc`:** `GITHUB` is present with `"enabled": false`; its command and environment are unchanged. The `GITHUB_SECURITY` server entry and the root rule `"GITHUB_SECURITY_*": "deny"` are removed. `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` entries are byte-identical to the previous `main`.
- **Fixture:** `harness/config-validation/github-mcp-servers.json` holds exactly three entries — `GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH` — each with unchanged command and environment.
- **Seven `agents/*.md`:** every `GITHUB_*` rule that was `allow` becomes `deny` at the same position (first, before the specific namespace rules); the `GITHUB_SECURITY_*` rule is removed from all seven; the `GITHUB_OAUTH_*` and `GITHUB_CODE_REVIEWER_*` rules and the ordered OAuth tool denies are unchanged from step 1.
- **Gate 9 (`check_coach_exclusivity.py` + Tier B suite):** asserts that the `GITHUB` entry exists with `enabled` exactly `false` (a removed entry, `enabled: true` and a missing key each fail); that the GitHub server set and fixture are exactly the three remaining servers (a fourth fails); that `GITHUB_SECURITY` is absent by prefix (no such server entry, no key starting with `GITHUB_SECURITY_` in the root permissions or any agent front-matter, wildcard or tool-level); that no agent file carries a `GITHUB_*: allow` rule; and that representative `GITHUB_<tool>` IDs resolve to `deny` for every agent. The namespace policy, server flag pin, constants, checks and PASS-message clause that named `GITHUB_SECURITY` are removed; the rule-order check covers `GITHUB_OAUTH_*` and `GITHUB_CODE_REVIEWER_*` after `GITHUB_*`. Every mutation has a negative fixture; the existing `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` pins are unchanged.
- **Identity probe (`harness/probes/verify-github-identities.py` + test):** keeps the checks of the owner personal access token (`GITHUB_PERSONAL_ACCESS_TOKEN` -> `fpittelo` / `3135901`, used by the `gh` CLI and the disabled rollback entry) and of `GITHUB_CODE_REVIEWER` (`devfpittelo` / `327061373`); no longer names the `GITHUB` or `GITHUB_SECURITY` servers; its test suite and the Admin guide §2.3 table agree (a test compares them).
- **Topology wording:** two enabled GitHub MCP servers (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`) plus the disabled `GITHUB` rollback entry; three-entry fixture. Updated in the gate docstring/PASS message, agent comments, `harness/README.md`, arc42 01/02/03, the Admin guide and the addenda.

### Rollback (C2)

Rollback is a **full revert of the #581 squash commit** through the normal trunk lifecycle: a revert/fix branch off `main`, a pull request targeting `main`, green CI and a formal `@code-reviewer` approval — no direct commit or push to `main`. Then pull the working directory and restart the OpenCode background service with the HOME secrets loaded, and verify (identity probe and tool list). Flipping `GITHUB.enabled` to `true` alone is **not** the rollback path: gate 9 fails on it and every agent still carries `GITHUB_*: deny`, so a flip restores no access; only the full revert restores the step-1 state (`GITHUB` enabled, `GITHUB_*: allow`, the `GITHUB_SECURITY` entry, rule, policy, fixture entry and probe row).

### Re-provisioning security alerts (C7)

The security-alert capability is absent until a separate decision (MADR) is approved. That decision must **not** re-add `GITHUB_SECURITY` (the absence gate forbids it) and must **not** widen `GITHUB_OAUTH` scopes, flags or deny table. Two concrete options exist: (i) a read-only `gh api` allowlist limited to the alert endpoints, which requires a `@cyber-security`-only bash carve-out through the existing root `gh api *` deny plus a gate assertion and fixture (separate decision); or (ii) a dedicated read-only fine-grained token or GitHub App on a separate server. The re-open trigger is enabling secret scanning, Dependabot alerts or CodeQL on any HOME repository.

### Residuals (required by the @cyber-security verdict C1–C7)

| ID | Residual | Disposition / mitigation |
| :--- | :--- | :--- |
| **R5 (updated)** | The step-1 double-credential window is closed. `GITHUB` is disabled-but-present with the `{env:GITHUB_PERSONAL_ACCESS_TOKEN}` environment — one configuration edit from a static-token server; the PAT stays exported for the `gh` CLI and the rollback entry (PO D5). | Mitigated by the gate `enabled` is-false assertion, the unchanged command/environment fixture pin, no `GITHUB_*: allow` in any agent file and deny resolution. **Removal trigger:** explicit PO declaration that the transition is complete, then a separate issue removes the entry and the deny rules (and updates the gate). |
| **R2 (updated)** | Single credential model for board MCP work: per-process interactive OAuth login with **no MCP fallback server**; each restart requires login; five-minute binary wait vs one-minute client timeout; timeout-then-verify; 401 after revocation; organization approval/SAML. The `gh` CLI with the static PAT remains for releases and label fallback; `GITHUB_CODE_REVIEWER` is unchanged. | Accepted (PO D6); no-leak and timeout-then-verify rules in all five OAuth-enabled specs and the scrum-board skill; Admin guide §2.6/§2.9 document the re-login procedure and the no-fallback consequence. |
| **R8 (updated)** | `GITHUB_SECURITY` is retired (PO D3): server entry, root rule, agent rules, gate policy/check, fixture entry and probe row removed; the security-alert capability is absent (dormant at retirement: 0/3 toolsets with a live source, every probe 403, audit 2026-12-08). | Re-provisioning route per C7 (separate decision; neither re-adding the retired server nor widening `GITHUB_OAUTH`); dedicated absence assertion prevents re-entry; re-open trigger is enabling secret scanning, Dependabot alerts or CodeQL on any HOME repository. |
| **R12 (new)** | No standing identity probe for the in-memory `GITHUB_OAUTH` token — the environment-token probe cannot read it. | OAuth identity is verified ad hoc by a fresh `get_me` read in AC4 and by GitHub-side attribution under `@fpittelo`; R3 same-UID process memory exposure is unchanged for five agents. |
| **R1 (updated)** | Account-wide write-capable `repo` grant across every repository and organization the signed-in account can reach, including `kvasir-inc`, for five agents. | Accepted (PO D1, D4); bounded by the ordered tool deny table (2 / 11 / 13) after the namespace allow; gate 9 pins table, order and last-match-wins resolution; `GITHUB` is disabled (MADR-0037) and a full revert is the only rollback. |
| **R3 (updated)** | In-memory token / same-UID process memory exposure (RR1 class) for five agents; no token file on disk. | Accepted; no token file; per-process login; revocation runbook in the Admin guide; **R12** records the absence of a standing identity probe for the OAuth token. |
| **R4 (updated)** | WORK-pane visibility of `GITHUB_OAUTH` for five agents until the WORK profile on the HOME machine is removed (PO D2; separate follow-up issue to be opened). | Accepted (PO D2); Admin guide WORK-pane warning retained; no WORK-side override. |
| **R6 (updated)** | Organization-resource token capabilities beyond the 46-tool binary inventory (settings, webhooks, deploy keys, invitations) reachable with the `repo` scope — **INFERRED** from GitHub scope semantics, not probed live. | Accepted residual; the ordered deny table bounds the binary tool surface; recorded in arc42 §3. |
| **R7 (updated)** | The tool deny set is a version-bound v2.2.0 enumeration; a pin bump, flag change or toolset change could compose a new write tool. | Re-open trigger on any pin bump, flag change or toolset change; deny names bound to the committed v2.2.0 inventory fixture (fail-closed on typo/unknown); gate 9 runs Tier A on every push. |
| **R9 (updated)** | Authorization-URL tool-response fallback: if the last-resort channel is used, the authorization URL enters the model context and local session transcript. | No-leak rule in all five OAuth-enabled specs and the Admin guide; evidence records login names, scopes and call status only. |
| **R10 (updated)** | Silent static-PAT fallback if the empty `GITHUB_PERSONAL_ACCESS_TOKEN` override is removed; public embedded client secret / PKCE-only control. | Gate 9 is the fail-closed control for the one-key empty-override environment and exact argv; the command/environment fixture is the three-entry form; `GITHUB_CODE_REVIEWER` is byte-identical. |
| **R11 (updated)** | Pre-existing `@scrum-master` bash allowlist `gh pr *` still permits `gh pr merge` under the static PAT despite the `GITHUB_OAUTH_merge_pull_request` tool deny. | Unchanged, out of scope, recorded here; the deny bounds the MCP surface only. |
| **UNVERIFIED** | Long-session token expiry/refresh behaviour on pinned v2.2.0 (8-hour access token, 6-month refresh, silent mid-session refresh) — not measured; no >8 h session was observed in the AC4 evidence. | Carried forward explicitly from MADR-0036; the timeout/re-login path is the accepted fallback until an operator measurement is recorded. |

## Consequences

- **Positive:** board MCP work depends on one credential model (`GITHUB_OAUTH`); the double-credential window closes; `GITHUB` stays available as a gate-pinned full-revert rollback entry; the dormant security-alert surface, its root rule, seven agent rules, gate checks and probe row are removed; every mutation is machine-rejected by gate 9 with a negative fixture; `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` are unchanged.
- **Negative:** while the OAuth login is pending there is no GitHub MCP fallback for board work (the `gh` CLI with the static PAT and `GITHUB_CODE_REVIEWER` remain available); the disabled `GITHUB` entry still holds the token environment reference; the security-alert capability is absent; the OAuth token has no standing identity probe; long-session token expiry/refresh remains unverified.
- **Mitigations:** gate 9 `enabled` is-false assertion, unchanged fixture command/environment pin, `GITHUB_*: deny` in all seven agents with representative deny resolution, prefix absence assertion for the retired namespace, probe parity between the script and Admin guide §2.3, documented re-login, restart-with-secrets and full-revert rollback procedures, concrete decision-gated re-provisioning route, and the recorded removal trigger for the disabled entry.

## Security Review (MADR-0008)

`@cyber-security` verdict **APPROVE-WITH-CONDITIONS** (2026-12-18, comment 7833898390), conditions C1–C7 folded into #581 and implemented in this change: C1 fixture holds exactly three entries and topology wording is three-entry / two enabled plus one disabled rollback entry; C2 rollback is a full revert through the trunk lifecycle (a flip is not rollback); C3 prefix-scoped absence and GITHUB deny resolution with a negative fixture per mutation; C4 probe keeps the owner-PAT check alongside `GITHUB_CODE_REVIEWER` and the Admin guide table agrees; C5 Admin guide runbook, removal of stale fallback text and consistent topology wording; C6 residual rows R5/R2/R8/R12/UNVERIFIED and the carried rows in MADR-0037, arc42 §3 and the dated addenda; C7 concrete, decision-gated security-alert re-provisioning route. STRIDE delta: Spoofing neutral, Tampering down (double-credential window closed), Repudiation neutral, Information Disclosure down (surface removed, same-UID memory residual R3 stands), Denial of Service up/accepted (no MCP fallback until login, R2), Elevation of Privilege down for `GITHUB` and unchanged for `GITHUB_OAUTH` (R1/R7).

## Addendum — 2026-12-18 (Product Owner confirmation, #595 and #596)

On 2026-12-18 the Product Owner confirmed that the WORK profile is no longer installed on the HOME machine, that its files including its secrets file are fully removed, and that the WORK configuration is not in use on any machine (records on #595 and #596). Only the HOME profile is installed on the HOME machine.

Effect on residual R4 (WORK-pane visibility of `GITHUB_OAUTH`, recorded in the residual table above): **dormant on the HOME machine, not closed**. The path does not exist there; the acceptance of the Product Owner (decision D2, MADR-0036) stands; the controls are unchanged; and the removal of the WORK secrets file is **not** a mitigation of R4. R4 becomes active again if a WORK profile, or any other second profile merged over the HOME base layer, is installed on a machine that uses the HOME configuration as base layer. No accepted risk is withdrawn. The decision text above is unchanged.
