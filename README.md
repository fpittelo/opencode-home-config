# OpenCode Home Configuration

**Personal AI agents, skills, MCP tools, and global profile** for Frederic Pitteloud (@fpittelo).

This repository implements the **Golden Architecture v3.1** — decoupled from enterprise work agents, MCP servers, and data, with native workspace scoping, `{env:VAR}` secret interpolation, and zero hardcoded credentials. [MADR-0034](docs/adr/0034-enable-selective-epfl-ai-inference-in-home-profile.md) records the explicit provider-only exception: four optionally selectable EPFL AI models; WORK/professional content remains out of scope.

## Repository Structure

```
opencode-home-config/
├── .github/workflows/
│   ├── ci.yml                  # Native per-PR quality gate + Gitleaks scan
│   ├── deep-validation.yml     # Scheduled deep checks (render validation, full-history scan)
│   ├── dod-closeout.yml        # Report-only post-merge DoD closeout signal
│   └── harness-image-build.yml # Runner + docs-validator image builds
├── .gitignore
├── install.sh                 # Idempotent Linux/WSL bootstrap
├── install-github-mcp.sh      # Latest-release github-mcp-server installer + weekly timer
├── opencode.jsonc            # Global default profile for HOME
├── agents/                   # HOME SCRUM Team Agents (7)
│   ├── architect.md
│   ├── coach.md
│   ├── code-reviewer.md
│   ├── cyber-security.md
│   ├── developer.md
│   ├── devops.md
│   └── scrum-master.md
├── docs/                     # arc42 architecture, MADRs (index: docs/adr/README.md), guides, history/, vendor/
│   ├── Admin-and-User-Guide.md
│   ├── adr/
│   ├── architecture/arc42/
│   ├── history/
│   └── vendor/               # Vendored OpenRouter skills manifest (hash table)
├── harness/                  # SSOT quality gate runner, config & docs validators
│   ├── README.md
│   ├── check_arch_coverage.sh  # Path-derived architecture-coverage gate (CI)
│   ├── config-validation/
│   ├── docker/               # Runner/docs-validator images (deep-validation / image-build workflows)
│   ├── docs-validation/
│   ├── doctor.sh             # Report-only operator posture check
│   ├── dod_closeout_verify.py  # Verifier logic run by dod-closeout.yml
│   ├── probes/               # Operator-run probes (never wired into CI)
│   ├── run.sh
│   └── run-config-gate.sh
├── skills/                   # Personal Skills (25)
│   ├── arc42-documentation/
│   ├── coach/
│   ├── docker-expert/
│   ├── fastmcp-builder/
│   ├── find-skills/
│   ├── gcp-docs/
│   ├── github-scrum-board/
│   ├── harness-engineering/
│   ├── herdr/
│   ├── home-governance/
│   ├── kis-yagni/
│   ├── madr-adr/
│   ├── mermaid-diagrams/
│   ├── openrouter-agent-migration/
│   ├── openrouter-analytics-schema/
│   ├── openrouter-benchmarks/
│   ├── openrouter-images/
│   ├── openrouter-models/
│   ├── openrouter-stt/
│   ├── openrouter-tts/
│   ├── openrouter-typescript-sdk/
│   ├── openrouter-video/
│   ├── opentofu-iac/
│   ├── release-automation/
│   └── test-driven-development/
└── tests/                    # Regression test suites (standard launch & secrets)
    └── test_standard_install.py
```

**Vendored skills:** the nine `openrouter-*` skills are byte-identical, instruction-only copies of [`OpenRouterTeam/skills`](https://github.com/OpenRouterTeam/skills) pinned at commit `a110aad6072364da5e8017efc7a7873262164b11` (2026-12-08) — provenance, per-file SHA-256 and the bump procedure live in [docs/vendor/openrouter-skills.md](docs/vendor/openrouter-skills.md).

## Installation

**Prerequisite — harness container runtime (WSL2 side):** install rootless Podman manually inside WSL2 (`sudo apt-get install -y podman`), give your user `/etc/subuid` + `/etc/subgid` ranges, and confirm it with `podman info` (`rootless: true`) — without the ranges rootless startup fails. `install.sh` verifies that `podman` is on `PATH` (fail-closed, **presence only** — it does not assert rootless mode or the subuid ranges) and never installs it (installation needs root; [MADR-0024](docs/adr/0024-adopt-podman-as-the-local-container-runtime-for-mcp-servers.md)). Podman is now **harness-only**: it backs the `harness/run.sh` container fallback, which resolves the runtime from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418). The `INTERVALS` MCP server is the **official Intervals.icu MCP Connector** — a hosted remote Streamable HTTP endpoint with CIMD OAuth sign-in and no API key ([MADR-0043](docs/adr/0043-transition-the-intervals-mcp-server-to-the-official-intervals-icu-mcp-connector-with-cimd-oauth.md), #635); it no longer uses a container and `install.sh` no longer pre-pulls a Coach image. CI-side runner images stay Docker-based (MADR-0024 D1). The connector requires an active Intervals.icu Supporter plan and is currently in beta.

```bash
git clone git@github.com:fpittelo/opencode-home-config.git ~/projects/opencode-home-config
cd ~/projects/opencode-home-config
chmod +x install.sh && ./install.sh
```

Then populate `~/.config/opencode/.secrets.env` with your API keys (`export VAR=` entries; the file is created with `chmod 600`). It is sourced by `~/.bashrc` and `~/.profile`; launch the standard `opencode` command from an interactive shell.

## Deploy & freshen

**Deploy (Linux/WSL, unchanged):** clone the repository into your Linux/WSL home and run the idempotent installer:

```bash
git clone git@github.com:fpittelo/opencode-home-config.git ~/projects/opencode-home-config
cd ~/projects/opencode-home-config
chmod +x install.sh && ./install.sh
```

**Freshen (Linux/WSL):** pull the latest `main` (fast-forward only, fail-closed prechecks) and re-run the idempotent installer in one command:

```bash
cd ~/projects/opencode-home-config && ./freshen.sh
```

**Windows via WSL2:** native Windows and Git Bash are **unsupported** — use WSL2. The clone must live inside the WSL filesystem (for example `~/projects/opencode-home-config`), never under `/mnt/c`. From PowerShell:

```powershell
wsl -- bash -lc 'git clone git@github.com:fpittelo/opencode-home-config.git ~/projects/opencode-home-config && chmod +x ~/projects/opencode-home-config/install.sh && ~/projects/opencode-home-config/install.sh'
wsl -- bash -lc 'cd ~/projects/opencode-home-config && ./freshen.sh'
```

`freshen.sh` refuses a dirty tree, a non-`main` branch, a detached HEAD, or an in-progress merge/rebase/cherry-pick, never resets/rebases/stashes, delegates secrets handling to `install.sh`, and takes no options.

## 🚀 Standard launch and secrets (MADR-0042)

The HOME/WORK profile separation mechanism is **retired** ([MADR-0042](docs/adr/0042-return-to-standard-opencode-launch-and-retire-profile-separation.md)); the WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596).

**Standard launch:** `install.sh` symlinks `opencode.jsonc`, `agents/`, and `skills/` into `~/.config/opencode/`, and standard `opencode` reads those symlinks at startup. No wrapper command and no environment configuration override exist.

**Secrets:** `~/.config/opencode/.secrets.env` (mode 600, inside the mode-700 config directory) holds `export VAR=` entries. `install.sh` wires one canonical `[ -f <abs $DEST>/.secrets.env ] && source <abs $DEST>/.secrets.env` line into both `~/.bashrc` and `~/.profile` (idempotent; unrelated lines preserved) and migrates an older profile-scoped secrets file into it per the merge matrix (values are never printed; the old file is removed only after a successful migration). If neither file exists, the **four-variable** template is created (`OPENROUTER_HOME_API_KEY`, `EPFL_AI_API_KEY`, `GITHUB_PERSONAL_ACCESS_TOKEN`, `GITHUB_TOKEN_CODE_REVIEWER`). `GITHUB_TOKEN_PROJECTS` and the retired Intervals.icu API-key/athlete-ID exports are scrubbed (the official Intervals.icu connector uses OAuth with no API key — MADR-0043); the systemd user-environment secret import stays retired (unset + verify); the legacy `/AI_OS_ROOT` switcher is removed; `install.sh` fails closed on any group/world-readable `.secrets*.env` file.

**Launching:** run standard `opencode` from an interactive shell (or source the file first) — non-interactive shells do not inherit the secrets. To restart the background service with secrets loaded:

```bash
( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )
```

**Config invariant:** every MCP environment value is `{env:VAR}`-only or empty (CI-enforced via gitleaks + config gate); `opencode.jsonc` literal read/edit denies cover `.secrets*.env` and the broad `.config/**/*.env` deny remains unchanged.

**Herdr (VIDAR):** Herdr hosts standard `opencode` panes; `herdr agent list` recognizes each OpenCode instance independently. Invariant: pane **screen history stays OFF** — pane output may contain secrets/personal data; never enable capture, never scrape pane content.

**Residual risks (MADR-0010 mapped by MADR-0042):**

1. Same-UID `/proc/<pid>/environ` exposure — carried forward and widened to every interactive shell environment (RR1).
2. Shared `~/.local/share/opencode/` (`auth.json`, `mcp-auth.json`, session DB, logs, tool output) — carried forward; **explicit PO risk-acceptance (@fpittelo, 2026-10-10)**: provider OAuth logins are global and no data-dir split is performed (RR2).
3. Config-merge key leakage — mitigated by the `{env:}`-only invariant (CI-enforced); the cross-profile merge concern no longer applies (RR3).
4. Herdr screen history must stay OFF — re-verify after Herdr or opencode upgrades (RR4).
5. **Widened-exposure residual:** secrets live in every interactive shell environment and are inherited by all its children — never run untrusted code from a shell carrying `.secrets.env`; recorded in MADR-0042 with explicit `@cyber-security` sign-off (RR5).
6. The systemd user environment must stay secret-free — `install.sh` unsets and verifies; re-check after upgrades (RR6).
7. Secrets files live outside any repo — host backups and dotfile copies are secret-bearing; keep them out of any synced store (RR7).
8. `.secrets.env` is the standard secrets path again (mode 600 under mode 700) — the retired profile-scoped file is migrated and removed; RR8 is re-scoped without withdrawing any accepted risk.
9. RR9 (shared profile-wrapper convergence) is retired with the profile separation mechanism.

## Recommended Directory Structure on VIDAR

```
~/projects/
├── opencode-home-config/          ← this repo (HOME config, standard launch)
└── HOME/                           ← personal projects
    └── my-personal-project/
```

The former WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596), and the profile separation mechanism is retired (MADR-0042). The [Migration Plan v3.1 (historical)](docs/history/opencode-config-migration-plan-v3.1.md) remains a historical record, not current guidance.

## Security

- **Zero hardcoded secrets:** All credentials use `{env:VAR}` interpolation. The official Intervals.icu MCP Connector authenticates by OAuth (CIMD) — no long-lived Intervals API key is stored in `.secrets.env` or config ([MADR-0043](docs/adr/0043-transition-the-intervals-mcp-server-to-the-official-intervals-icu-mcp-connector-with-cimd-oauth.md)).
- **Standard secrets file:** `~/.config/opencode/.secrets.env` (mode 600, inside the mode-700 config dir), `export VAR=` entries, sourced from `~/.bashrc` and `~/.profile`, never committed (covered by `.gitignore`); `install.sh` fails closed if any `.secrets*.env` file is group/world-readable.
- **Widened-exposure residual:** secrets are present in every interactive shell environment and inherited by its children — recorded in [MADR-0042](docs/adr/0042-return-to-standard-opencode-launch-and-retire-profile-separation.md) with explicit `@cyber-security` sign-off; the systemd user environment stays secret-free (unset + verify).
- **Gitleaks scanning:** CI pipeline scans every push and PR.

## Governance

This repository follows the HOME SCRUM trunk+tag lifecycle (MADR-0017): `main` is the single persistent trunk; feature branches squash-merge into `main` only; releases are semantic tags `vX.Y.Z` + GitHub Releases cut from `main` under one explicit PO approval. All merges require 100% clean CI.

The GitHub Projects board **`HOME Squad Planning`** is **RETIRED** (MADR-0022, #400): the execution SSOT is and remains the `status::*` issue labels + sprint-marker sub-issues — every board transition runs on labels alone. No Projects v2 field writes are possible or expected. Milestones are retired (MADR-0013); agents manage the full lifecycle with zero PO clicks.

---

**Architecture:** Golden Architecture v3.1  
**Author:** `@architect` (HOME SCRUM Squad)  
