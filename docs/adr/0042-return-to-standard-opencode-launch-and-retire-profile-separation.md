# MADR-0042: Return to standard OpenCode launch and retire profile separation

- **Status:** accepted
- **Date:** 2026-12-23
- **Deciders:** @fpittelo (Product Owner), @architect, @developer, @cyber-security (MADR-0008 review 2026-12-23 — verdict APPROVE-WITH-CONDITIONS, issue #627 comment 7984721996)
- **Driven by:** issue #627 · Supersedes MADR-0010 (#244/#253) · Builds on #595/#596 (WORK profile removed from the HOME machine) and #597 (docs sync)

## Context

OpenCode loads the configuration symlinked into `~/.config/opencode/` (`opencode.jsonc`, `agents/`, `skills/`). MADR-0010 (#244/#253) replaced the pre-#244 standard launch and shared `~/.config/opencode/.secrets.env` path with a per-pane profile selection mechanism: a shared `profiles.sh` snippet defining `oc-home()`/`oc-work()` wrappers, `OPENCODE_CONFIG`/`OPENCODE_CONFIG_DIR` prefix-assignments, and profile-scoped secrets files (`.secrets-home.env` / `.secrets-work.env`) sourced inside the wrapper subshell.

On 2026-12-18 the Product Owner confirmed that the WORK profile was removed from the HOME machine — including its files and its secrets file — and that the WORK configuration is not in use on any machine (records on #595 and #596; documentation synced in #597). On 2026-12-23 the Product Owner issued the directive: *"I want to stop using 'oc-home' when starting Opencode. Back to standard. My HOME and WORK profile separation management is not needed anymore."*

With only one profile installed, the wrapper mechanism provides no isolation benefit while retaining operational complexity: a generated shell snippet, environment config overrides, profile-scoped secret files, rc source-line management, and a `profiles.sh` convergence coupling with another profile installer. Returning to standard `opencode` launch restores the pre-#244 secrets path `~/.config/opencode/.secrets.env` sourced from `~/.bashrc` and `~/.profile`. The trade-off is a **widened-exposure residual**: secrets are now present in every interactive shell environment and inherited by its children, rather than confined to a wrapper subshell. That residual requires explicit `@cyber-security` sign-off (MADR-0008 routing) before this MADR is accepted.

## Decision Drivers

- **KIS / YAGNI (#180):** the HOME/WORK profile separation mechanism is no longer needed; remove it rather than maintain an unused wrapper layer.
- **Standard launch:** `opencode` reads the global symlinks `install.sh` already creates (`opencode.jsonc`, `agents/`, `skills/`); no wrapper, no `OPENCODE_CONFIG`/`OPENCODE_CONFIG_DIR` override, no `profiles.sh`.
- **Standard secrets path:** `~/.config/opencode/.secrets.env` (mode 600, inside the mode-700 config directory) with `export VAR=` entries, sourced by both `~/.bashrc` and `~/.profile`; `opencode.jsonc` keeps consuming `{env:VAR}` and its literal read/edit denies cover `.secrets*.env`.
- **Operational clarity:** launch from an interactive shell (or source the file first); non-interactive shells do not inherit the secrets (standard pre-#244 behaviour); the explicit sourced service-restart command stays available.
- **Preserved security posture:** mode 600 secrets under mode 700 config dir, `umask 077`, fail-closed permission assertion, secret-free systemd user environment (unset + verify; no import), legacy switcher cleanup, `GITHUB_TOKEN_PROJECTS` scrub, gitleaks green, secrets never printed.
- **Explicit residual sign-off:** the widened-exposure residual and the mapped MADR-0010 residuals are recorded here and reviewed by `@cyber-security` before acceptance and merge; no accepted risk is silently withdrawn.
- **Historical accuracy:** MADR-0010's decision text and addenda remain untouched except its `Status:` line; accepted historical ADRs and `docs/history/` are untouched.

## Considered Options

### Option 1: Keep the profile separation mechanism and wrappers (status quo)

- Pros: no change to current launch workflow; wrapper-confined secrets remain a narrower exposure.
- Cons: the WORK profile was removed and separation is not needed; the wrapper layer, generated snippet, config overrides, profile-scoped secrets file, and convergence coupling remain pure maintenance cost (KIS/YAGNI); the Product Owner explicitly directed a return to standard launch. Rejected.

### Option 2: Standard `opencode` launch with `~/.config/opencode/.secrets.env` sourced from shell rc files (chosen)

- Pros: restores the simplest pre-#244 model; standard `opencode` reads the installed symlinks; one standard secrets file with `export VAR=` entries sourced by `~/.bashrc` and `~/.profile`; explicit sourced service restart remains available; migration from the profile-scoped file preserves values without printing them; aligns with the Product Owner directive.
- Cons: secrets are present in every interactive shell environment and inherited by its children (widened-exposure residual, requiring explicit `@cyber-security` sign-off); non-interactive shells do not inherit the secrets; a legacy profile-scoped secrets file must be migrated safely.

### Option 3: Standard launch with systemd user-environment secret import

- Pros: services and GUI launchers would see the secrets without rc sourcing.
- Cons: broader export surface than shell sourcing; stale values persist across installs; MADR-0010 already retired this path, and the systemd user environment must stay secret-free. Rejected.

### Option 4: Standard launch wrapped by a new command that only sources secrets

- Pros: would retain subshell confinement like the retired wrapper.
- Cons: still a non-standard launch wrapper and the same complexity the Product Owner asked to remove; the explicit sourced service-restart command already covers non-interactive needs; rejected (KIS/YAGNI).

## Decision Outcome

Chosen option: **Option 2 — standard `opencode` launch with `~/.config/opencode/.secrets.env` sourced from `~/.bashrc` and `~/.profile`, retiring the HOME/WORK profile separation mechanism.**

- **Standard launch.** `install.sh` symlinks `opencode.jsonc`, `agents/`, and `skills/` into `~/.config/opencode/`; standard `opencode` reads those symlinks at startup. No wrapper shell function, no `OPENCODE_CONFIG`/`OPENCODE_CONFIG_DIR` override, and no `profiles.sh`.
- **Profile separation retired.** The `oc-home` and `oc-work` wrappers, the shared `profiles.sh` snippet, the `OPENCODE_CONFIG`/`OPENCODE_CONFIG_DIR` wrapper overrides, and the second-profile secrets mechanism (`.secrets-home.env` / `.secrets-work.env`) are retired. `install.sh` removes `~/.config/opencode/profiles.sh` unconditionally, removes retired wrapper/legacy-secret source lines from `~/.bashrc` and `~/.profile` (anchored to source lines so unrelated user lines are preserved), and appends the single canonical `[ -f <abs $DEST>/.secrets.env ] && source <abs $DEST>/.secrets.env` line to both rc files idempotently (exactly one occurrence per file after re-runs; login double-source is harmless).
- **Secrets path and format.** `~/.config/opencode/.secrets.env` (mode 600 under the mode-700 config directory) holds entries in `export VAR=` form; the six variables keep their exact names (`OPENROUTER_HOME_API_KEY`, `EPFL_AI_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`, `GITHUB_TOKEN_CODE_REVIEWER`, `INTERVALS_API_KEY`, `INTERVALS_ATHLETE_ID`). `opencode.jsonc` keeps `{env:VAR}` interpolation and its literal read/edit denies are `.secrets*.env`; the broad `.config/**/*.env` deny is unchanged.
- **Secrets migration matrix (`install.sh`).** A populated profile-scoped `.secrets-home.env` is migrated into `.secrets.env` (mode 600, trailing newline): target absent → install as `.secrets.env`; target absent and old absent → create the six-variable template; both populated → keep target values and name-anchored append missing variable names from the old file (ensure trailing newline, chmod 600); target exists but unpopulated → replace from the populated old file; old unpopulated → install as `.secrets.env` when target is absent; the old file is removed only after successful migration. `install`/`rm` only (no `mv`); secret values are never printed. `GITHUB_TOKEN_PROJECTS` is scrubbed; the fail-closed permission assertion uses the `.secrets*.env` glob.
- **Launch and service restart model.** Launch standard `opencode` from an interactive shell (or source the file first); non-interactive shells do not inherit the secrets. The explicit service-restart command stays `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`. The systemd user environment stays secret-free (unset + verify); no systemd import is reintroduced. Herdr is unchanged (pane screen history stays OFF).
- **Widened-exposure residual (explicit `@cyber-security` sign-off required).** Because `.secrets.env` is sourced by `~/.bashrc` and `~/.profile`, the secrets are present in **every interactive shell environment** and are inherited by all child processes of that shell (including MCP servers, agents, and tools spawned from it); they are no longer confined to a wrapper subshell. Same-UID processes can inspect those environments via `/proc/<pid>/environ`. This residual is accepted only after the recorded `@cyber-security` review covers it explicitly; `MADR-0008` routing applies before status `accepted` and before merge.
- **MADR-0010 residuals mapped.** No accepted risk is silently withdrawn:
  - **RR1 — same-UID `/proc/<pid>/environ` exposure:** carried forward, active, and widened to every interactive shell environment (and its children) rather than only a running pane process.
  - **RR2 — shared provider OAuth token store (`~/.local/share/opencode/auth.json`, `mcp-auth.json`):** carried forward unchanged; the explicit PO risk-acceptance (MADR-0010 MC5, 2026-10-10) stands and no OpenCode data-dir or OAuth-store split is performed (out of scope).
  - **RR3 — config-merge key leakage via the global base layer:** retained invariant — every MCP environment value stays `{env:VAR}`-only or empty, CI-enforced (gitleaks + config gate); the cross-profile merge concern is structurally moot after retirement.
  - **RR4 — Herdr screen history must stay OFF:** carried forward active (pane output may contain secrets/personal data); re-verify after Herdr or OpenCode upgrades.
  - **RR5 — children inherit secrets:** carried forward and **widened** — all children of an interactive shell inherit `~/.config/opencode/.secrets.env`, not only a pane wrapper subshell; this is the widened-exposure residual above.
  - **RR6 — systemd user environment must stay secret-free:** carried forward active — `install.sh` unsets and verifies; no systemd import is reintroduced.
  - **RR7 — secrets files live outside any repo:** carried forward active — `.secrets.env` is outside the repo, covered by `.gitignore`, mode 600 under a 700 directory; host backups and dotfile copies are secret-bearing.
  - **RR8 — legacy shared `.secrets.env` retired:** re-scoped by this supersession — `.secrets.env` is the standard secrets path again; the retired profile-scoped `.secrets-home.env` is migrated and removed, and the same mode-600/700, fail-closed assertion, and idempotent source-line controls apply (no accepted risk withdrawn).
  - **RR9 — `profiles.sh` convergence asymmetry (WORK installer #177 full-file heredoc removes `oc-home()`):** **retired** together with `profiles.sh` itself.
- **WORK `oc-work()` consequence.** If a WORK profile were installed elsewhere, its `oc-work()` wrapper function is removed when the HOME `install.sh` removes the shared `profiles.sh`; no wrapper mechanism remains. The WORK profile was removed from the HOME machine (#595/#596), no WORK repository is edited here, and no WORK artifact is reinstalled or removed beyond retiring the shared snippet on this host. This consequence is accepted and recorded.
- **Historical ADRs note.** MADR-0010's decision text and 2026-12-18 addendum remain untouched; only its `Status:` line becomes `superseded (superseded by MADR-0042)`. Accepted historical ADRs (e.g. 0014, 0022, 0024, 0034, 0035, 0036, 0037, 0038) and `docs/history/` are untouched; no `decision-log.md` entry is made (MADR class). `docs/adr/README.md` annotates 0010 superseded and adds 0042.

## Consequences

- **Positive:** standard `opencode` launch restored; single `~/.config/opencode/.secrets.env` path with `export VAR=` entries sourced by both rc files; simpler installer without wrapper provisioning or config overrides; idempotent anchored rc provisioning; safe, no-print migration from the retired profile-scoped file; explicit sourced service restart; systemd remains secret-free; docs, arc42, harness gates, probes, and regression suites synced; MADR-0010 superseded cleanly.
- **Negative / risks:** the widened-exposure residual — secrets are present in every interactive shell environment and inherited by all children, and same-UID `/proc/<pid>/environ` exposure widens; non-interactive shells do not inherit the secrets and must source the file or use the sourced service-restart command; migration must preserve populated values and remove the old file only after success; the retired `oc-work()` function disappears for any WORK installation elsewhere; the literal read/edit denies must match `.secrets*.env`.
- **Mitigations:** mode 600 under mode-700 config directory, `umask 077`, fail-closed `.secrets*.env` permission assertion, anchored and idempotent rc cleanup/provisioning, `install`/`rm` only, secret values never printed, `{env:VAR}`-only invariant, gitleaks, systemd unset + verify, Herdr screen history OFF, explicit sourced service restart, machine-tested migration/rc/launch behaviour (`tests/test_standard_install.py`), and the recorded `@cyber-security` review covering the widened-exposure residual and residual mapping before acceptance and merge.

## Security Review (MADR-0008)

Recorded `@cyber-security` review on 2026-12-23 (issue #627 comment 7984721996; reviewed state commit `a795a84`): verdict **APPROVE-WITH-CONDITIONS**. The review explicitly covers:

- the **widened-exposure residual** — secrets present in every interactive shell environment and inherited by all children, no longer confined to a wrapper subshell; same-UID `/proc/<pid>/environ` exposure widened; rated `severity::medium`, accepted for the single-user HOME workstation threat model given the retained controls; and
- the **MADR-0010 residual mapping** RR1–RR9 — RR1 carried forward and widened; RR2 carried forward unchanged (PO MC5 risk-acceptance stands); RR3 retained as the `{env:VAR}`-only invariant; RR4 active; RR5 widened (= the widened-exposure residual); RR6 active (systemd unset + verify); RR7 active; RR8 explicitly re-scoped (`.secrets.env` standard path with equivalent controls); RR9 explicitly retired with `profiles.sh`; **no accepted risk is silently withdrawn**; `GITHUB_OAUTH` WORK-pane R4 (MADR-0036 D2) remains dormant, not closed.

Conditions and disposition: **C1** docs/arc42 keep the widened scope and reference this review, gates 1–25 green — met; **C2** migration-matrix and no-print coverage in `tests/test_standard_install.py`, Deep Validation on the squash-merge commit verified asynchronously per MADR-0028 — covered; **C3** normalize migrated lines to `export VAR=` or document the requirement — documented in the Admin guide §2.3 (`export VAR=` requirement); **C4** RR6 post-install systemd probe — `install.sh` unsets and verifies, tests cover it, read-only host probe reports 0 secret variables; **C5** MADR-0010 text untouched except its `Status:` line — verified. `Status:` moves to `accepted` after this recorded review.
