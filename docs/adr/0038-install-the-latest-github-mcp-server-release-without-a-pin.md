# MADR-0038: Install the latest github-mcp-server release without a pin

- **Status:** accepted
- **Date:** 2026-12-18
- **Deciders:** @fpittelo (Product Owner — decisions and risk acceptance, 2026-12-18), @architect, @cyber-security (MADR-0008 design review — APPROVE-WITH-CONDITIONS, conditions C1–C12, issue #592 comment 7836642320)

## Context

`github-mcp-server` was pinned in `install.sh` (`GITHUB_MCP_VERSION="2.2.0"` + `GITHUB_MCP_TARBALL_SHA256`) under MADR-0002 decision point 3, with a weekly pin-freshness drift workflow and a pin-consistency gate (MADR-0026, #446). The pin required a manual reviewed bump for every upstream release: the installed binary stayed at 2.2.0 while upstream published 2.3.0 and 2.4.1; the drift workflow opened issue #498 for 2.3.0 and #570 followed, but no sprint scoped the bump.

The Product Owner asked (2026-12-18, #592): *"I want to make sure to use the latest production release of the github mcp server. I want to avoid pinned version requiring regular loss of time to update the configuration for this kind of update."*

`@devops` and `@cyber-security` advised against removing the pin: the checksum check at install time compares the download only against the checksums file of the same release; a new version would reach the live configuration without a review; its binary runs with the user's access and can read the secrets file of the HOME profile; and new tools would reach the five agents allowed to use `GITHUB_OAUTH` without a per-agent decision.

The Product Owner decided otherwise and accepted the risk explicitly. The design review recorded APPROVE-WITH-CONDITIONS (C1–C12) on the issue; the conditions are implemented in this change and the residual risks are recorded below.

On 2026-12-18 the Product Owner further decided that the `gh` command stays installed from the Ubuntu archive (*"the source must stay from ubuntu"*); that version has no attestation command. The installer therefore verifies **no build attestation** — only the checksums file of the release and the pre-activation check of the tool lists apply — and the absence is explicitly accepted as residual R8.

## Decision Drivers

- **Product Owner decision (2026-12-18, binding):** *"I accept the risk of a compromised release. The pin does not stay."* and *"Deployment is automatic."*
- **Latest production release only:** resolve the latest non-draft, non-prerelease release with a version-shaped tag; never a prerelease, never a downgrade.
- **Fail-closed supply chain:** verify the tarball against the release checksums file (exact asset name) BEFORE extraction or execution; no build attestation is verified on this machine — the `gh` command stays installed from the Ubuntu archive, which has no attestation command, explicitly accepted as residual R8 (Product Owner decision 2026-12-18).
- **No unreviewed tool surface:** the installer lists the tools of the three configured server commands in an isolated sandbox and compares each list exactly (both directions) with the committed inventory; a tool-list change is held back until a reviewed pull request updates the inventory and classifies every tool.
- **No silent state:** atomic activation, one-step rollback copy, a mode-0600 local record outside the repository, a lock serializing timer and manual runs, and a visible local marker plus journal log when a release is held back.
- **Narrow automation (KIS/YAGNI):** a weekly systemd user timer runs only the narrow installer; it carries no credential, writes no profile or configuration file and never restarts the OpenCode background service. A new binary becomes active at the next background-service start.
- **Reviewed classification:** one committed classification table is the single source for the per-agent tool decisions (unknown = denied); the per-agent deny rules, the reviewer `--exclude-tools` and the inventory must agree with it in both directions.

## Considered Options

### Option 1: Keep the pin and continue manual reviewed bumps

- Pros: every release reviewed before use; independent provenance preserved by a pinned hash; no new install machinery.
- Cons: repeated manual work — exactly what the Product Owner asked to avoid; lag reached two unapplied releases (2.3.0, 2.4.1).
- Outcome: rejected by the Product Owner decision: *"The pin does not stay."*

### Option 2: Resolve and install the latest release automatically with compensating controls (CHOSEN)

- Pros: no pinned version to maintain; latest production release installed on a fixed weekly cadence; checksum verification fails closed; pre-activation tool-list check blocks unreviewed new tools; atomic activation, rollback copy, local record; narrow timer with no secret and no restart.
- Cons: an unreviewed binary is executed in an isolated sandbox before activation; a compromised upstream release that passes its own checksums would reach the machine (no build attestation is verified — R8); tool-name-only check cannot see behaviour changes of same-name tools.
- Outcome: chosen by the Product Owner (2026-12-18).

### Option 3: Resolve `releases/latest` inside `install.sh` with no tool check

- Pros: smallest change.
- Cons: fails closed only against a corrupted download (same-release checksum trust), silently executes and activates new tools without classification, no rollback copy/record; rejected by `@cyber-security` (C2, C4, C6, C11).
- Outcome: rejected.

## Decision Outcome

Chosen option: **"Option 2 — latest-release installer with compensating controls"**, because the Product Owner decided that the pin does not stay and deployment is automatic; the compensating controls bound the concrete harms that were not accepted (extraction/execution before verification, unclassified tools reaching agents, unisolated enumeration, an over-broad timer, a second credential or silent failure).

Product Owner decisions recorded on #592 (2026-12-18):

1. **The `gh` command on the machine (decided 2026-12-18, superseding the earlier "upgrade `gh`" decision).** The `gh` command stays installed from the Ubuntu archive (*"the source must stay from ubuntu"*); that version has no attestation command. The installer verifies **no build attestation**; `@fpittelo` accepts the absence explicitly as residual R8. The checksums file of the release and the check of the tool lists apply. *"ok to all"* to the decisions.
2. **New tools in the latest release (2.4.1).** `update_issue_status` is classified individually: new pull request and file write tools are denied to `@scrum-master` and `@cyber-security` and allowed to `@architect`, `@developer` and `@devops`; new write tools in the toolsets of the reviewer server are added to its excluded tools. `update_issue_status` is an issue write tool in the reviewer toolsets: excluded from the reviewer server, denied to `@cyber-security` alongside `issue_write`/`sub_issue_write`, allowed to the other four `GITHUB_OAUTH` agents. `create_repository` and `fork_repository` stay denied to all five `GITHUB_OAUTH` agents.
3. **Activation.** A new binary becomes active when the background service next starts; there is no automatic restart.
4. **Residual risks.** `@fpittelo` accepts R1 by the decision to remove the pin, *"ok to all"* to the decisions and residuals R2–R7 recorded below, and explicitly accepts R8: no build attestation of a downloaded release is verified on this machine; only the checksums file of the release and the check of the tool lists apply.

Mechanism:

- **Narrow installer `install-github-mcp.sh`:** platform guard (Linux x86_64), `flock` lock, `releases/latest` resolution with `draft=false`, `prerelease=false` and a `^v[0-9]+\.[0-9]+\.[0-9]+$` tag, fixed HTTPS release URLs (`--proto '=https' --tlsv1.2`), exact asset-name checksum verification (`sha256sum -c`) before any extraction; **no build attestation step and no `gh` dependency** (Product Owner decision 2026-12-18, residual R8); equal-version idempotent no-op and no downgrade.
- **Pre-activation tool-list check:** for the three commands in `harness/config-validation/github-mcp-servers.json`, MCP `initialize` + `tools/list` only (no login, no tool call), in an emptied environment, a private temporary directory, network isolated via `unshare -rn` (fail closed when unavailable), hard 30 s timeout, process-group cleanup, duplicates rejected; exact set equality in both directions with the committed inventory (`reviewer-tool-inventory.json`, version baseline 2.4.1, covering `GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`). A difference leaves the previous binary byte-identical, names the added/removed tools in the log and in the held-back marker, and exits non-zero.
- **Atomic activation and local state:** stage in the target directory and `mv` onto `~/.local/bin/github-mcp-server`; the immediately previous binary is kept as a rollback copy; the installed version, checksum, source tag and timestamp are recorded mode 0600 in `~/.local/state/opencode-home/github-mcp-installed.json`; held-back releases leave a marker `github-mcp-held-back` (mode 0600) and a journal log. On any failure the previous binary, rollback copy and record stay unchanged.
- **Classification table:** `harness/config-validation/github-mcp-tool-classification.json` names every tool of the inventory and its allowed agents plus reviewer disposition; unknown = deny. Gate 9 (`check_coach_exclusivity.py`) asserts agreement in both directions with the per-agent `GITHUB_OAUTH` deny lists, the reviewer `--exclude-tools`/deny set and the inventory, with a negative fixture per mutation. The recorded `mcp_version` is the baseline the lists were measured from, not an install pin.
- **Weekly timer:** `install.sh` writes `~/.config/systemd/user/opencode-github-mcp-installer.service` (`Type=oneshot`, `ExecStart=<repo>/install-github-mcp.sh`, `RuntimeMaxSec=300`, `NoNewPrivileges=yes`) and `.timer` (`OnCalendar=weekly`, `Persistent=true`) and enables the timer when the user manager runs. The unit carries no `EnvironmentFile`, no credential, no profile/config write and no restart.
- **Removed:** the version and checksum block in `install.sh`, the pin-consistency gate and suite (`test_pin_consistency.py`), `.github/workflows/pin-freshness.yml`, `check_pin_freshness_workflow.py` and its suite, and their wiring in `harness/run-config-gate.sh` and Deep Validation. Gate 19 is retired; gate 20 (`check_github_mcp_installer.py`) replaces the static pin invariants and Tier B `test_install_github_mcp.py` covers the installer behavior. The external-prerequisite inventory now covers the new installer and its commands (`unshare`, `flock`, `python3`); `gh` is not declared for the installer.

### Compensating controls (from @cyber-security C1–C12)

| Condition | Implementation |
| :--- | :--- |
| C1 — one narrow installer, no pin literal | `install-github-mcp.sh` owns release resolution/download/verification/activation; `install.sh` carries no `GITHUB_MCP_VERSION`/`GITHUB_MCP_TARBALL_SHA256` (gate 20); strict version-shaped tag, draft/prerelease rejected, fixed HTTPS URLs, exact asset name, no downgrade/equal no-op. |
| C2 — verify before extraction (amended by PO decision 2026-12-18, residual R8) | checksum (`sha256sum -c` on the exact asset) before `tar`; missing asset or mismatch stops with no extraction, no execution, previous binary/record unchanged, marker written; build attestation explicitly omitted by the Product Owner (`gh` stays installed from the Ubuntu archive, no `gh` dependency in the installer — residual R8). |
| C3 — atomic activation, rollback copy, record, lock | staged `install -m 0755` + rename; fixed rollback path replaced only on successful activation; 0600 record outside the repository with version/sha256/asset/source tag/tool-list result/timestamp only; `flock` serializes timer and manual runs; failures leave binary, rollback copy and record unchanged. |
| C4 — pre-activation tool check over all command shapes | three server commands from `github-mcp-servers.json`; exact set equality in both directions with the committed inventory; `env` scrubbed dict, private temp dirs, `unshare -rn` fail-closed, 30 s timeout, process-group kill, initialize + tools/list only, no login/tool call, duplicates rejected. |
| C5 — visible blocked outcome | stderr/journal log naming version, reason and added/removed tool names; held-back marker file (0600); non-zero exit; inventory changes only through a reviewed PR. |
| C6 — one classification table, fail-closed, SSOT, gate 9 re-bound | `github-mcp-tool-classification.json`; gate 9 fails on missing row, extra row, per-agent deny mismatch, reviewer exclude mismatch, unknown agents, invalid disposition; negative fixture per mutation; `load_reviewer_inventory()` no longer reads `install.sh`. |
| C7 — OAuth pins unchanged; first-start witness controls | `GITHUB_OAUTH` argv, forbidden flags, empty override, fixture and five-agent allow set unchanged; Admin guide adds consent-page/scopes/identity/no-token-file checks after the first start of a new version. |
| C8 — narrow timer | user-level oneshot service running only `install-github-mcp.sh`, weekly `OnCalendar` with `Persistent=true`, `RuntimeMaxSec`, `NoNewPrivileges=yes`; no secret/profile/config/restart; activation at next service start. |
| C9 — removal complete, invariants re-expressed, wiring/docs updated | pin block, pin-consistency suite, pin-freshness workflow/checker/suite and their wiring removed; gate 20 + Tier B suites re-express the invariants (checksum before extraction, no `gh` dependency); prerequisites inventory, harness README, arc42 and Admin guide updated; drift issues #498 and #570 to be closed by `@scrum-master` as retired with a pointer to #592/MADR-0038. |
| C10 — records | this MADR, indexed and accepted; dated addenda to MADR-0002 (D3) and MADR-0026; arc42 §3 residual summary and current-state wording; Admin guide procedure. |
| C11 — v2.4.1 measured and every new tool individually classified | tool lists measured from the installed 2.2.0 binary and the 2.4.1 release tarball (extracted in a temporary directory, never installed) in the isolated sandbox; `update_issue_status` added as an individual row; `create_repository`/`fork_repository` stay denied to all five; reviewer deny/exclude set grows to 16. Evidence records names and counts only. |
| C12 — out of scope stays closed | no change to scopes, flags, command, empty override or OAuth login; no PAT retirement or `GITHUB_CODE_REVIEWER` change; no change to other pinned artifacts or the Coach image; no automatic restart; no `GITHUB_OAUTH` agent-set change beyond classifying 2.4.1 tools; no WORK profile change; no new credential/workflow write permission; tests use local fixtures and never download a release. |

### Residual risks accepted by the Product Owner (@fpittelo, 2026-12-18)

| # | Residual risk | Why it remains | Acceptance |
| :--- | :--- | :--- | :--- |
| R1 | A compromised or malicious upstream release reaches the machine and runs with the user's access, without review. Checksum verification is same-release trust, and no build attestation is verified on this machine (R8). | Conditions C1–C3 bound provenance and verification, not upstream trustworthiness. | **Accepted:** *"I accept the risk of a compromised release. The pin does not stay."* |
| R2 | The pre-activation tool-list check executes the unreviewed binary on the machine before anyone has reviewed it (same UID; host filesystem readable during the listing; network disabled only when `unshare -rn` is available — absent → fail closed). | C2/C4 require scrubbed env, private temp dir, network isolation and timeout, but same-UID filesystem exposure cannot be fully prevented without a sandbox. | **Accepted** (*"ok to all"*, R2–R7). |
| R3 | The tool check compares tool names only. A tool that keeps its name but changes its behaviour, schema or arguments passes unnoticed (also under `GITHUB_CODE_REVIEWER` with the `@devfpittelo` PAT). | Tool-name equality blocks added/removed tools; same-name behaviour change is inside the accepted compromised-release risk. | **Accepted** (*"ok to all"*). |
| R4 | A blocked release is visible only in the local journal log and held-back marker; nobody is notified. Automatic activation occurs at the next background-service start without review or notification. | C5/C8 add record + journal + Admin guide, not a push notification (YAGNI); no automatic restart (availability/activation timing). | **Accepted** (*"ok to all"*; *"Deployment is automatic."*). |
| R5 | A new binary can change the OAuth path beyond what the configuration pins (embedded OAuth application/client, login flow, token storage on disk); the consent page and post-first-login file search are human witnesses, not machine controls. | C7 pins configuration only; a compromised binary can still alter behaviour — inside the accepted R1. Mandatory witness checklist at the first start of each new version. | **Accepted** (*"ok to all"*). |
| R6 | The installer, the timer and the local record run with the user's own access; the tool inventory is checked on the machine, not in CI. A malicious installer/binary could modify user-writable state; local record, rollback copy and fixture are static and CI has no binary to enumerate. | Same-UID class as MADR-0010 RR1; C3/C6/C8/C9 constrain but cannot eliminate it. | **Accepted** (*"ok to all"*). |
| R7 | The installed version can be newer than the version the inventory was measured from, as long as the tool lists match; the carried-forward `GITHUB_OAUTH` account-wide `repo` reach and long-session token expiry/refresh (`UNVERIFIED`) remain unchanged. | Documentation/record semantics; the recorded `mcp_version` is a baseline label, not a pin; not changed by #592. | **Accepted** (*"ok to all"*). |
| R8 | **No build attestation of a downloaded release is verified on this machine; only the checksums file of the release and the check of the tool lists apply.** | The `gh` command stays installed from the Ubuntu archive (*"the source must stay from ubuntu"*); that version has no attestation command and the installer has no `gh` dependency. | **Accepted explicitly by the Product Owner (2026-12-18).** |

## Consequences

- **Positive:** no pinned version or checksum maintenance for `github-mcp-server`; the latest production release reaches the machine automatically on a weekly cadence; the checksum is verified fail-closed against the release checksums file before extraction; a release that changes the tool list is blocked until a reviewed PR updates the inventory and classifies every new tool; atomic activation, one-step rollback copy and a 0600 local record make any failed run leave state unchanged; the classification table is the single SSOT for the tool decisions; the timer touches no secret and never restarts the service.
- **Negative:** a compromised upstream release could reach the machine (accepted R1); the unreviewed binary is executed in an isolated sandbox before activation (accepted R2); behaviour changes of same-name tools are invisible (accepted R3); blocked releases are only locally visible (accepted R4); OAuth path changes need the human witness checks (accepted R5); local state drift is bounded but not eliminated (accepted R6); the installed version can be newer than the inventory baseline (accepted R7); no build attestation is verified on this machine (accepted R8); gate 19 (pin-freshness) and the pin-consistency gate are gone.
- **Mitigations:** C1–C12 compensating controls as amended by the R8 decision, the pre-activation sandboxed check, the classification-table gate with bidirectional assertions and negative fixtures per mutation, the static gate 20, the behavioral Tier B installer suite, the Admin guide first-new-version checklist (consent page expected application and scopes, identity, no token file written) and the documented rollback procedure.

## References

- Issue #592 (Product Owner request and decisions 2026-12-18, AC1–AC9, residual R1–R8; Product Owner decision of 2026-12-18 that `gh` stays from the Ubuntu archive and no build attestation is verified — residual R8)
- @cyber-security design review on #592 (comment 7836642320, APPROVE-WITH-CONDITIONS C1–C12)
- Supersedes MADR-0002 decision point 3 and MADR-0026 for `github-mcp-server`; dated addenda in both records (accepted text unaltered)
- `install-github-mcp.sh`, `install.sh`, `harness/config-validation/reviewer-tool-inventory.json`, `harness/config-validation/github-mcp-tool-classification.json`, `harness/config-validation/check_coach_exclusivity.py`, `harness/config-validation/check_github_mcp_installer.py`, `harness/config-validation/test_install_github_mcp.py`, `docs/Admin-and-User-Guide.md`, `docs/architecture/arc42/`

## Addendum (2026-12-23) — github-mcp-server 2.4.2 inventory update and `get_file_blame` classification (#629)

**Decision class:** dated annotation to the accepted decision above — **no new MADR** (C11 already mandates individual classification of every new tool) and no `decision-log.md` entry; the accepted text, C1–C12 and residuals R1–R8 above are untouched.

**Context.** On 2026-12-23 `install-github-mcp.sh` held back the upstream latest production release **2.4.2** (exit 1, previous 2.4.1 binary kept, `~/.local/state/opencode-home/github-mcp-held-back` marker written) because its measured tool lists add **`get_file_blame`** to all three configured commands (`GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`; removed none). This is the designed fail-closed signal of C5/C11: a reviewed PR must update the committed inventory and classification before activation.

**Decision.** Adopt the **2.4.2** tool inventory and classify `get_file_blame` individually:

- **Classification:** `get_file_blame` is **read-only** (git blame metadata for a repository file; same read class as `get_file_contents` / `get_commit`; `repos` toolset — already inside the reviewer toolsets). Allowed to all five `GITHUB_OAUTH` agents (`architect`, `cyber-security`, `developer`, `devops`, `scrum-master`); reviewer (`code-reviewer` / `GITHUB_CODE_REVIEWER`) disposition `allow`. No new write capability; no change to commands, argv, toolsets, environment, scopes or permissions; no new credential; no accepted residual withdrawn or weakened (R1–R8 unchanged).
- **Inventory baseline:** `reviewer-tool-inventory.json` `mcp_version` → `2.4.2`; `get_file_blame` added to `commands.GITHUB` (**48** tools), `commands.GITHUB_CODE_REVIEWER` (**29**), `commands.GITHUB_OAUTH` (**48**) and `tools` (**45** = 27 read + 2 formal review-write + 16 non-review write). `toolsets` (4), `review_write_tools` (2), `non_review_write_set` (16) and `exclude_tools` (**16**, unchanged) stay as accepted. The classification table gains the one `get_file_blame` row; `unknown_disposition` stays `deny`.
- **Evidence:** measured from the 2.4.2 tool lists, names only; no release is downloaded in CI (C12). Activation of 2.4.2 and completion of the #627 host migration are recorded as post-merge operator evidence on #629 (names, counts, version and record fields only — no token material).
