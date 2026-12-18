# MADR-0022: Consolidate GitHub MCP topology to three servers

- **Status:** accepted
- **Date:** 2026-10-24
- **Deciders:** @fpittelo (Product Owner), @architect; @cyber-security (MADR-0008 review — **APPROVE-WITH-CONDITIONS**, 2026-10-24; conditions C1–C8)

## Context

`opencode.jsonc` currently declares **five** `github-mcp-server` instances (all the same pinned v2.0.2 native binary, launched with different tokens/toolsets):

| Server | Token identity | Tools | Schema | Role |
| :--- | :--- | ---: | ---: | :--- |
| `GITHUB` | `@fpittelo` | 46 | 123.6 KB | Core board work (5 agents) |
| `GITHUB_CODE_REVIEWER` | **`@devfpittelo`** | 33 | 80.9 KB | PR review under separation of duties (#83) |
| `GITHUB_ACTIONS` | `@fpittelo` (same PAT) | 4 | 11.7 KB | CI run/step-log triage |
| `GITHUB_SECURITY` | `@fpittelo` (same PAT), `--read-only` | 6 | 15.1 KB | Dependabot / secret-scanning / CodeQL alerts |
| `GITHUB_PROJECTS` | `@fpittelo` (distinct `project`-scope PAT) | 3 | 14.5 KB | Projects v2 roadmap view |

The Product Owner observed (2026-10-24) that the GitHub MCP surface looks bloated with little value returned. A live `tools/list` audit of the pinned binary (this record's evidence) establishes three facts:

1. **Only one extra server carries a distinct identity.** `GITHUB_CODE_REVIEWER` authenticates as `@devfpittelo` for separation of duties. `GITHUB_ACTIONS`, `GITHUB_SECURITY`, and `GITHUB_PROJECTS` all act as `@fpittelo`, so a leak of that PAT reaches all of them regardless of process count — they provide **no credential containment**.
2. **Server count does not drive per-agent context cost.** MADR-0002 (#106) proved `permission: deny` removes denied MCP schemas from the prompt. Folding every server into one would yield 56 tools / 150.5 KB on a single process, but each agent would still see only the schemas it is allowed. The real cost of extra servers is **configuration surface, credential surface, and process count** — not tokens.
3. **Two servers have non-identity justification, one has none.** `GITHUB_SECURITY` runs `--read-only` at process start — a token-independent boundary on the only surface that can read raw secret material (MADR-0011 finding 4). `GITHUB_ACTIONS` is fail-closed namespace scoping over the destructive monolithic `actions_run_trigger`. `GITHUB_PROJECTS` serves a feature already demoted to an optional view (MADR-0018, #339) and depends on a broad `project`-scope PAT — the one instance that is pure liability.

Prior decisions in force: MADR-0011 provisioned `GITHUB_ACTIONS`/`GITHUB_SECURITY` and rejected `projects` (YAGNI); MADR-0014 introduced `GITHUB_PROJECTS` and its credential; MADR-0018 superseded MADR-0014's planning-SSOT claim while leaving its server/credential decisions in force; MADR-0020 retired the `GITHUB_RELEASES` FastMCP server on the rationale that a small server surface reachable by the pinned `gh` CLI under the same identity is not worth its carriage cost.

## Decision Drivers

- **KIS / YAGNI (#180):** retire MCP servers whose functional surface is unused or already reachable by a cheaper mechanism.
- **Least privilege and separation of duties:** preserve the single genuine identity boundary (`GITHUB_CODE_REVIEWER`) and the single process-level control (`--read-only`).
- **Credential minimization (Swiss nLPD):** eliminate the broad `project`-scope PAT carried for an optional, non-blocking feature.
- **Precedent (MADR-0020):** a small MCP surface performed by the pinned `gh` CLI under the same identity should not be carried as a server.
- **MADR-0008 security routing:** permission- and credential-affecting changes require `@cyber-security` review before spec finalization.

## Considered Options

### Option 1: Status quo (five servers)

- Pros: zero work; architecture unchanged.
- Cons: retains a broad-scope PAT for a demoted feature; retains fail-closed scoping achievable another way; leaves the perceived bloat unaddressed.

### Option 2: Retire `GITHUB_PROJECTS` only (four servers)

- Pros: removes the clearest liability (unused feature + `project` PAT); minimal blast radius.
- Cons: leaves `GITHUB_ACTIONS` as a shared-identity server whose containment benefit is zero; does not reach the Product Owner's ask.

### Option 3: Retire `GITHUB_PROJECTS` and `GITHUB_ACTIONS`; retain `GITHUB_SECURITY` (three servers)

- Pros: removes the dead feature and its PAT; removes a shared-identity server whose only value is fail-closed scoping (recreatable with explicit denies); preserves the one real process-level boundary (`--read-only`) and both identity boundaries; CI triage is already available via the pinned `gh` CLI under `@fpittelo`, matching the MADR-0020 pattern.
- Cons: CI triage loses MCP structured schemas and moves to a gated bash command surface, requiring allowlist and gate updates.

### Option 4: Fold all extended toolsets into one `@fpittelo` server (two servers)

- Pros: fewest processes.
- Cons: loses the `--read-only` process-level guarantee on the secret-exposing surface; makes the destructive `actions_run_trigger` fail-open under the shared `GITHUB_*` allow unless every agent adds explicit denies. Rejected on least-privilege drivers.

## Decision Outcome

Chosen option: **Option 3 — three servers**, because it removes every server that is not load-bearing while preserving both identity boundaries and the one remaining process-level control:

1. **Retire `GITHUB_PROJECTS`.** Remove the server, the `GITHUB_PROJECTS_*` root baseline and per-agent rules, and **revoke** the `project`-scope PAT (`GITHUB_TOKEN_PROJECTS`) — revocation, not downgrade, is the control (@cyber-security C1). Supersedes MADR-0014's server/credential decisions; the roadmap view retires entirely (its execution role was already removed by MADR-0018).
2. **Retire `GITHUB_ACTIONS`.** Remove the server, the `GITHUB_ACTIONS_*` baseline and per-agent rules; serve CI triage via the pinned `gh` CLI (`gh run list`, `gh run view --log`, `gh workflow run`) under `@devops`'s scoped bash allowlist, with `@developer` retaining read-only triage. **The retirement is only safe once the bash deny guardrail exists** (`gh run delete`, `gh cache delete`, `gh auth`, and `gh api` arbitrary-write — @cyber-security C4–C6): the namespace control may be deleted only after its bash replacement is in place. Supersedes MADR-0011's `GITHUB_ACTIONS` server decision.
3. **Retain `GITHUB_SECURITY`.** `--read-only` remains the only token-independent guard on the surface that reads raw secret material; MADR-0011's `GITHUB_SECURITY` decision stays in force.
4. **Retain `GITHUB` and `GITHUB_CODE_REVIEWER`** unchanged — the base server and the separation-of-duties identity.
5. **Same-change updates (implementation issues):** `opencode.jsonc` MCP block and baselines; `agents/*.md` per-agent rules; `harness/config-validation/check_coach_exclusivity.py` + tests (the machine control); `docs/architecture/arc42/01-context-and-building-blocks.md` §1.1 namespace enumeration and §5 building blocks; the `github-scrum-board` skill; and the `install.sh` secrets template (`GITHUB_TOKEN_PROJECTS` removal).

## Consequences

- **Positive:** five MCP processes become three; one broad-scope PAT and one namespace are retired; two large agent-spec rule sets and their gate entries disappear; the remaining topology maps one-to-one to genuine boundaries (identity SoD, process-level read-only).
- **Negative:** CI triage loses MCP structured schemas and moves to a `gh` bash surface, which is a broader command family than four typed tools; the optional roadmap view is gone entirely; per-agent context size is essentially unchanged (deny-filtering already removed the schemas), so this is a simplification, not a latency win.
- **Mitigations:** `@cyber-security` reviews this design and the resulting specs under MADR-0008 before they finalize — specifically the PAT revocation path and the new `gh run`/`gh workflow` bash surface; the bash allowlist is deny-guarded in the MADR-0020 style (destructive sub-commands such as `gh run delete` machine-denied); `check_coach_exclusivity.py` and its test are updated in the same change so a regression fails CI.
- **Residual risks (to be recorded at acceptance):** the retired `actions_run_trigger` mono-tool residual (MADR-0011) disappears with the server, but the replacement `gh` command surface must be scoped as tightly as the tools it replaces.

## Security Review (MADR-0008)

`@cyber-security` verdict **APPROVE-WITH-CONDITIONS** (2026-10-24). The two retentions (`GITHUB_CODE_REVIEWER` identity SoD, `GITHUB_SECURITY` `--read-only`) are confirmed sufficient; the shared `GITHUB` server's default toolsets exclude `actions`, `code_security`, `secret_protection`, and `dependabot`, so no MCP-level fail-open arises from removing either namespace. Eight conditions gate spec finalization:

- **#400:** C1 revoke the `project` PAT outright (downgrade is insufficient); C2 same-change reference sweep across `opencode.jsonc`, `agents/*.md`, `check_coach_exclusivity.py` + tests, `install.sh`, arc42, and docs; C3 **host-side scrub** of the `export GITHUB_TOKEN_PROJECTS=` line from the existing `.secrets-home.env` (the `install.sh` template edit only helps fresh hosts) plus systemd unset/verify parity.
- **#401:** C4 root-baseline deny guardrail added to `permission.bash` **and** `BASELINE_DENY_TAIL` in the same change (order-sensitive pin + truth-table row); C5 minimum deny set `gh run delete*`, `gh cache delete*`, `gh auth *`, `gh api *`; C6 `@devops`-only carve-out for `gh workflow run/enable/disable`, `gh run cancel`/`rerun` (the retired `actions_run_trigger` equivalent) via `AGENT_DEVIATIONS`; C7 explicit `@developer` read-only posture (`gh run list/view/watch` only); C8 record the structural weakening (bash string-glob ≠ schema-typed boundary; destructive `gh` sub-commands ship allowed by default until the tail is edited).

Residual risks recorded for arc42 §3: `gh api` arbitrary-write / `gh auth token` disclosure on the unifying `@fpittelo` bash surface, workflow-log content as an indirect prompt-injection vector, and the un-migrated-host PAT export — full table in the review on PR #402.

## Addendum (2026-12-08)

**MADR-0011 C8 closure — `GITHUB_SECURITY` flag validation is now machine-implemented.** The 2026-12-08 audit (@architect + @developer, PO-approved **KEEP-with-changes**) found that MADR-0011 C8's flag-validation clause had no gate behind it: deleting `--read-only` from `opencode.jsonc` passed CI green. `check_coach_exclusivity.py` (gate 9) now asserts, from the already-parsed `mcp` block, that `GITHUB_SECURITY` is enabled, launches a binary whose basename is exactly `github-mcp-server`, carries exactly one `--toolsets=` argument whose comma-split value as a **set** equals `{code_security, secret_protection, dependabot}` (reorder passes; extra, dropped or duplicate entries fail), and carries `--read-only`.

Dated annotation to the retained decision (no alteration of the accepted text above):

- `--read-only` is **currently redundant** — all six tools exposed by the pinned v2.2.0 `tools/list` dump are read-only by construction (audit 2026-12-08) — and **becomes load-bearing at v2.3.0**, where upstream adds alert-*write* tools to these toolsets (upstream PRs #3887/#3888/#3889).
- The exact-set toolset pin **subsumes C8's `projects`/`discussions`/`all` ban**: any broadened toolset fails set equality.
- The surface is currently **dormant** (0 of 3 toolsets has a live data source on HOME repos); recorded in `arc42/03` §1 and §3 with its retirement trigger and migration path (#507).

## Addendum (2026-12-13) — reviewer `issues` toolset for independent AC verification

**Decision class:** dated annotation to the retained `GITHUB_CODE_REVIEWER` decision (decision 4 above) — **no standalone replacement MADR** is created. Cross-references: **MADR-0011** (curated GitHub MCP toolset expansion and per-agent permission scoping — the per-agent deny posture this addendum extends) and **MADR-0002 D1** (toolset restriction at the source — the reason the toolset set, not a process flag, is the scoping lever).

**Context.** `@code-reviewer` could not verify an issue's Acceptance Criteria independently: the reviewer server exposed only `context,repos,pull_requests`, so scope was judged from the PR description — content the author controls. Adding the `issues` toolset fixes that, but a live probe of the pinned `github-mcp-server` **v2.2.0** inventory established that the `issues` toolset advertises **10 tools: 6 read-only** (including `issue_read`, `list_issues`, `search_issues`, and metadata reads) **and 4 write-capable** — `issue_write`, `add_issue_comment`, `sub_issue_write`, `update_issue_comment`. `update_issue_comment` can rewrite issue/PR conversation comments, i.e. tamper with DoD and audit evidence. Process-wide `--read-only` is **not** an option: it would remove the mandatory PR review tools this role exists for.

**Decision.** Add only the `issues` toolset to the existing reviewer server — toolset set becomes exactly `{context, repos, pull_requests, issues}`, i.e. **33 → 43 advertised tools** on v2.2.0 — and deny all four write-capable tools at the tool level in `agents/code-reviewer.md`, **after** `GITHUB_CODE_REVIEWER_*: allow` (last-match-wins), in this fixed order: `issue_write`, `add_issue_comment`, `sub_issue_write`, `update_issue_comment`. The reviewer command carries **no `--features`** and **no `--read-only`**. Identity, PAT scopes, secrets, PR review writes, merge/tag/release authority and every other agent's permissions are unchanged.

**Machine control (gate 9, `check_coach_exclusivity.py` + its Tier B suite).** The gate asserts the reviewer server exists, is enabled and invokes `github-mcp-server`; exactly one `--toolsets=` argument whose comma-split value as a **set** equals `{context,repos,pull_requests,issues}` (reordered CSV passes; dropped/extra/duplicate fails); all four denies present with value `deny`, only in `agents/code-reviewer.md`, after the namespace allow and in the mandated order; no root-level tool-specific reviewer key; no unknown reviewer tool key; and neither `--features` nor `--read-only`. Negative fixtures cover each of those mutations (AC8/C8).

**Version-bound residual — mandatory re-enumeration.** The deny set is an enumeration of *today's* write surface, so it is bound to the pin and the flags. **Any `github-mcp-server` pin bump, any feature-flag change, and any upstream toolset-composition change requires re-enumerating the WHOLE reviewer-exposed write surface before approval** — not only the `issues` toolset — including the v2.3.0 granular-write risks in every enabled toolset. The same re-enumeration applies if a toolset is added or removed. Recorded in `arc42/03` §3.

**Review trail.** `@cyber-security` MADR-0008 review: **APPROVE-WITH-CONDITIONS** (2026-12-13, C1–C9) after correcting the write-tool count from three to four; specification re-verified and **CONFIRMED** (comment 7670675301). **PO acceptance of this addendum design: comment 7670833174, explicit "Approve design", 2026-12-13.** The pre-existing reviewer repository/PR write surface (finding F6, including `merge_pull_request`) is explicitly **out of scope** and routed to #528.

## Addendum (2026-12-17) — reviewer write-surface reduction to formal review writes only

**Decision class:** dated annotation to the retained `GITHUB_CODE_REVIEWER` decision (decision 4 above) — **no standalone replacement MADR** is created. Cross-references: **MADR-0011** (curated GitHub MCP toolset expansion and per-agent permission scoping — the per-agent deny posture this addendum extends) and **MADR-0002 D1** (toolset restriction at the source — the reason the toolset set, not a process flag, is the scoping lever). Implementation issue: **#563**, executing **PO-approved Option 1** from the #528 security spike ([PO acceptance](https://github.com/fpittelo/opencode-home-config/issues/528#issuecomment-7802964304), [joint specification](https://github.com/fpittelo/opencode-home-config/issues/528#issuecomment-7802683134)).

**Context.** The #526 addendum left the pre-existing reviewer repository/PR write surface (finding F6) out of scope and routed to #528. A read-only v2.2.0 enumeration established the reviewer surface as **43 tools = 26 read + 17 write-capable**, of which only 2 are formal review writes (`pull_request_review_write`, `add_comment_to_pending_review`), 4 issue writes were already denied by #526, and **11 non-review write tools were unmitigated** (`merge_pull_request`, `create_pull_request`, `update_pull_request`, `update_pull_request_branch`, `add_reply_to_pull_request_comment`, `push_files`, `create_or_update_file`, `delete_file`, `create_branch`, `create_repository`, `fork_repository`). Under one reviewer identity those compose into a self-approval-and-merge chain (Elevation of Privilege / Tampering, HIGH). `@cyber-security` MADR-0008 baseline: **APPROVE-WITH-CHANGES**, conditions **C1–C8** incorporated in the spike and mandatory for this implementation.

**Decision.** Reduce the reviewer write surface to **exactly the two formal review-write tools** — target **28 tools = 26 read + 2 review-write** on v2.2.0 — with two independent layers driven by **one gate-9 SSOT constant** (ordered 15-name tuple):

1. **OpenCode permission layer.** Append the 11 new denies after the existing four, all AFTER `GITHUB_CODE_REVIEWER_*: allow` (last-match-wins), in this exact order: `issue_write`, `add_issue_comment`, `sub_issue_write`, `update_issue_comment`, `merge_pull_request`, `create_pull_request`, `update_pull_request`, `update_pull_request_branch`, `add_reply_to_pull_request_comment`, `push_files`, `create_or_update_file`, `delete_file`, `create_branch`, `create_repository`, `fork_repository`. `pull_request_review_write` and `add_comment_to_pending_review` remain allowed; no other agent's permissions, model, identity, PAT, or branch protection changes.
2. **MCP process layer.** `opencode.jsonc` adds exactly one `--exclude-tools=<same 15 names>` argument to the reviewer command. Toolsets remain exactly `{context, repos, pull_requests, issues}`; `--read-only`, `--features`, and `--lockdown-mode` remain absent (no pre-committed v2.3.0 artifact-tool deny, no toolset removal).

**Machine control and fixture (gate 9 / C1-C2).** `check_coach_exclusivity.py` derives the ordered agent deny keys and the expected `--exclude-tools` set from the single 15-tool constant and asserts: exclude set == deny set; neither review-write tool appears in the deny/exclude set; existing order/location/toolset/unknown-key invariants remain; `deny_set ⊇ fixture.non_review_write_set` (recognized extras do not weaken coverage; arbitrary unknown reviewer keys still fail); exactly one `--exclude-tools=<csv>` set-equal to the 15 names; a typo'd/unknown exclude fails **by effect** as well as string comparison (the fixture models upstream's silent-ignore semantics); fixture `mcp_version` == `install.sh GITHUB_MCP_VERSION`, fixture toolsets == configured reviewer toolsets, fixture `exclude_tools` == gate set; review-write tools retained. The committed fixture (`harness/config-validation/reviewer-tool-inventory.json`) is **tool-name-only** with `mcp_version`, `toolsets`, `tools`, `review_write_tools`, `non_review_write_set`, and `exclude_tools` — no schema/description snapshots. **CI limitation stated honestly:** CI does not run `install.sh` and has no pinned binary, so drift control is **fail-closed by fixture/process**, not live enumeration; the fixture is regenerated from live enumeration at every pin/flag/toolset change. No CI binary download is added.

**Runtime convergence evidence (C8).** The read-only operator probe `harness/probes/verify-reviewer-tool-surface.py` enumerates the reviewer MCP over stdio (`initialize`/`notifications/initialized`/`tools/list` only — never `tools/call`) and introspects the resolved OpenCode permission layer via `opencode debug agents`. It proves final command with 15 excludes: **28 advertised / 28 effective**, and same toolsets without excludes: **43 advertised / 28 effective**; no token value or hash is recorded or printed. Its hermetic regression suite is `test_reviewer_tool_surface_probe.py` (Tier B); the probe is operator-run and never wired into CI.

**Non-regression.** The documented formal-review flows — atomic `pull_request_review_write` `create(event)`, pending `create → add_comment_to_pending_review → submit_pending`, `get_reviews` read-back, `issue_read` AC reads, untrusted-content handling, and PR-review escalation — remain available and unchanged. This addendum changes no workflow, board transition, or approval semantics.

**Released v2.3.0 assessment — evidence limits and bump coupling.** The v2.2.0 figures (43/26/17, 15 denied/excluded, 2 retained, 28 final) are the only measured inventory. The released **v2.3.0** assessment is **release-note/upstream-PR-derived, not probe-derived**: no v2.3.0 binary was executed and no v2.3.0 inventory exists here. Upstream **PR3843** adds `pull_request_artifact_read/write` only behind explicit `--features=pull_request_artifacts` (off by default; keep `--features` banned and never pre-add their names); **PR3727** adds general-availability `resolutionReason` on the already-allowed `pull_request_review_write` (schema change only, no new authority/count); **PR3887–PR3889** add Dependabot/code-scanning/secret-scanning update tools outside reviewer toolsets, which do not alter reviewer accounting but keep `GITHUB_SECURITY --read-only` load-bearing.

**Named re-open triggers:** any `github-mcp-server` pin bump, any `--features` (especially `pull_request_artifacts`), any flag change, any toolset add/remove, or any upstream toolset-composition change. A future bump PR must carry both (1) reviewer whole-surface re-enumeration with updated fixture/deny/exclude/gate constant and probe evidence, and (2) `GITHUB_SECURITY --read-only` verification plus that server's own toolset re-enumeration in the same PR. No version bump is included in #563; the pin remains v2.2.0.

## Addendum (2026-12-17) — fourth GitHub server `GITHUB_OAUTH` (MADR-0035)

The topology decision above is **not reversed**: `GITHUB`, `GITHUB_CODE_REVIEWER` and `GITHUB_SECURITY` remain untouched. **MADR-0035** (#573) adds a fourth, separate evaluation server `GITHUB_OAUTH` on the same pinned binary using OAuth login (no token configured, in-memory token, `--oauth-scopes=repo,read:org`, empty `GITHUB_PERSONAL_ACCESS_TOKEN` override), scoped to `@architect` only. The replacement of `GITHUB` is a separate later decision. See MADR-0035 for the decision, residuals and gate pins; the topology is three production servers plus one evaluation server.


## Addendum (2026-12-17) — five-agent `GITHUB_OAUTH` access (MADR-0036, #576)

The three production servers remain untouched and `GITHUB` stays enabled during step 1. **MADR-0036** (#576) grants the fourth server `GITHUB_OAUTH` (added by MADR-0035) to `architect`, `cyber-security`, `developer`, `devops` and `scrum-master` — each with an ordered per-agent tool deny table (2 / 11 / 13) in one gate-9 shared table bound to the pinned v2.2.0 inventory and rules written after `GITHUB_*` — while `coach` and `code-reviewer` keep an explicit deny. Gate 9 extends the rule-order check to `GITHUB_OAUTH_*`, `GITHUB_CODE_REVIEWER_*` and `GITHUB_SECURITY_*` and resolves representative tool IDs over all four GitHub namespaces. The phase-out of `GITHUB` (disabled-but-present with a tracked removal trigger) and the retirement of `GITHUB_SECURITY` — not conversion — belong to step 2, a separate issue to be groomed once the AC4 evidence exists.

## Addendum (2026-12-18) — GITHUB disabled, GITHUB_SECURITY retired (MADR-0037, #581)

**Step-2 topology change (partial supersession).** **MADR-0037** (#581) disables the token-based `GITHUB` entry (`enabled: false`, command and environment unchanged, kept as the gate-pinned rollback entry) and replaces every `GITHUB_*: allow` rule with `GITHUB_*: deny` in the seven agent files (rollback is a full revert of #581). **This supersedes decision 3 above: `GITHUB_SECURITY` is retired** (PO decision D3, 2026-12-17) — the server entry, the root `GITHUB_SECURITY_*` rule, the seven agent rules, the gate-9 namespace policy/flag pin/check, the fixture entry and the identity-probe row are removed, with a prefix-based absence assertion preventing re-entry. The GitHub MCP topology is now **two enabled servers** (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`) plus the disabled `GITHUB` rollback entry; the gate and `github-mcp-servers.json` fixture hold exactly those three entries. The retained decisions 1, 2, 4 (for `GITHUB_CODE_REVIEWER`) and 5 — and the later reviewer/OAuth addenda — stand; see MADR-0037 for the residuals and the security-alert re-provisioning route.
