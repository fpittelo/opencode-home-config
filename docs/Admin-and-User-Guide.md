# Admin and User Guide — OpenCode HOME Configuration

> **Version:** v1.2.0 | **Date:** 2026-09-07 | **Author:** `@architect` (HOME SCRUM Squad)

---

## Table of Contents

1. [What is OpenCode?](#1-what-is-opencode)
2. [Admin Guide](#2-admin-guide)
   - [Prerequisites](#21-prerequisites)
   - [Installation](#22-installation)
   - [Secrets Management](#23-secrets-management)
   - [Directory Structure](#24-directory-structure)
   - [Trunk+Tag Git Lifecycle](#25-trunktag-git-lifecycle)
   - [MCP Servers](#26-mcp-servers)
   - [Herdr Agent Runtime](#27-herdr-agent-runtime)
   - [CI/CD Pipeline](#28-cicd-pipeline)
   - [Troubleshooting](#29-troubleshooting)
   - [GitHub PAT Permissions Checklist](#210-github-pat-permissions-checklist)
   - [Google Workspace MCP (read-only Gmail, Calendar, Drive)](#211-google-workspace-mcp-read-only-gmail-calendar-drive)
3. [User Guide](#3-user-guide)
   - [Starting a Session](#31-starting-a-session)
   - [Agents](#32-agents)
   - [Skills](#33-skills)
   - [MCP Tools](#34-mcp-tools)
   - [Models](#35-models)
   - [Daily Workflow](#36-daily-workflow)
   - [Dos and Donts](#37-dos-and-donts)
   - [Permission Posture & Safety Guardrails](#38-permission-posture--safety-guardrails)
4. [Switching Between HOME and WORK Profiles](#4-switching-between-home-and-work-profiles)
   - [How Profile Switching Works](#41-how-profile-switching-works)
   - [Switch to HOME Profile](#42-switch-to-home-profile)
   - [Switch to WORK Profile](#43-switch-to-work-profile)
   - [Verify Active Profile](#44-verify-active-profile)
   - [Project-Level Overrides (Deep-Merge Shielding)](#45-project-level-overrides-deep-merge-shielding)
   - [Warnings](#46-warnings)

---

## 1. What is OpenCode?

OpenCode is an AI-powered coding assistant that runs on your workstation. It uses **agents** (specialized AI personas like an architect, developer, or coach), **skills** (domain-specific knowledge modules), and **MCP tools** (external service connectors like GitHub and Intervals.icu) to help you work on projects. OpenCode reads a configuration file (`opencode.jsonc`) that defines which AI models to use, which agents and skills are available, and which external tools are connected.

You run OpenCode by navigating to a project directory and launching a profile wrapper — `oc-home` for the HOME profile, `oc-work` for the WORK profile (see §4). Bare `opencode` is unsupported for secret-bearing work: it loads only the global base layer with no profile-scoped secrets. The agents then help you plan, code, review, and manage your work — all from your terminal.

---

## 2. Admin Guide

This section is for the person who sets up and maintains the OpenCode environment on a workstation (e.g., VIDAR).

### 2.1 Prerequisites

| Requirement | Details |
|:---|:---|
| **OS** | Linux (tested on Ubuntu/Debian) |
| **Shell** | `bash` (for `~/.bashrc` + `~/.profile` sourcing) |
| **Podman** | Rootless, on the **WSL2 side** — the runtime `install.sh` verifies fail-closed (**presence only**: a `command -v podman` check; it does not assert rootless mode or the subuid ranges) and never provisions ([MADR-0024](adr/0024-adopt-podman-as-the-local-container-runtime-for-mcp-servers.md) D4). The `COACH_MAIN` MCP container runs on it (`podman run -i --rm --pull=missing …`, MADR-0024 D1/D2 — #417). Requires `/etc/subuid` + `/etc/subgid` ranges for your user (`usermod --add-subuids 100000-165535 --add-subgids 100000-165535 <user>`) — without them rootless startup fails |
| **OpenCode CLI** | Installed at `~/.opencode/bin/opencode` (v1.18.29+) |
| **Git** | Installed and configured with SSH keys for GitHub. `install.sh` verifies fail-closed (**presence only**) that `user.name` and `user.email` resolve — repo-local or global, whatever git would use for a commit here — and never sets an identity itself (#422). A fresh clone without one fails every commit with `empty ident name (for <...>) not allowed`, so configure it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"` |
| **openssl** | Installed (required by `install.sh` to verify the pinned `@playwright/mcp` tarball integrity, #207) |
| **Node.js + npx** | On the **WSL2 side**, **system-wide** (`sudo apt-get install -y nodejs npm`) — **not** nvm: the `opencode serve --service` daemon spawns MCP servers from its boot-environment PATH, and an nvm-managed node lives off that PATH (the #423 boot-chain failure mode). Required by the `BROWSER` MCP server, which runs via `npx @playwright/mcp@<pinned>` (MADR-0009); `install.sh` fail-closes on a missing `node`/`npx` (#435). No version pin — distro-managed OS toolchain (the pin philosophy applies to our artifacts, not the OS toolchain) |
| **GitHub account** | With access to `fpittelo/opencode-home-config` |

### 2.2 Installation

Clone-and-install commands: SSOT is [README — Installation](../README.md).

**What `install.sh` does:**

| Step | Action | Target |
|:---|:---|:---|
| 1 | Symlink the config file | `~/.config/opencode/opencode.jsonc` → repo's `opencode.jsonc` |
| 1 | Symlink the agents directory | `~/.config/opencode/agents` → repo's `agents/` |
| 1 | Symlink the skills directory | `~/.config/opencode/skills` → repo's `skills/` |
| 2 | Install pinned `github-mcp-server` v2.2.0 binary — downloaded from the official GitHub release, SHA256-verified against the published release checksums file (skipped if the pinned version is already installed) | `~/.local/bin/github-mcp-server` |
| 3 | Install pinned `herdr` v0.9.5 binary — downloaded from the official Herdr release, SHA256-verified against the pinned release-asset digest (skipped if the pinned version is already installed) | `~/.local/bin/herdr` |
| 4 | Verify the pinned `@playwright/mcp` v0.0.83 registry tarball (SHA512 via `openssl`; read-only pin-time audit — nothing is installed, `npx` resolves the pinned version at session start) | npm registry (verification only) |
| 5 | Verify the container runtime (`podman`, fail-closed) and pre-pull the pinned Coach image (idempotent — `--policy=missing`) | `ghcr.io/fpittelo/coach:latest` (Podman, anonymous — public package) |
| 6 | Provision `profiles.sh` with the `oc-home()` wrapper (appended without clobbering `oc-work()`) | `~/.config/opencode/profiles.sh` |
| 7 | Create or migrate the profile-scoped secrets file (chmod 600, umask 077; a populated shared `.secrets.env` is migrated into it and removed) | `~/.config/opencode/.secrets-home.env` |
| 8 | Retire the legacy mechanism: remove `.secrets.env` sourcing from `~/.bashrc` / `~/.profile`, unset the systemd user environment (verified secret-free), remove the legacy `/AI_OS_ROOT` switcher | `~/.bashrc`, `~/.profile`, systemd user session |

The installer is **idempotent** — running it again will update the symlinks but will NOT overwrite existing secrets files (`.secrets-home.env`).

### 2.3 Secrets Management

Secrets mechanics (profile-scoped files, per-pane wrapper-subshell sourcing, bare-`opencode` restriction): SSOT is [README — Per-pane profile selection](../README.md) and arc42 [Security & Privacy §1.1](architecture/arc42/03-cross-cutting-and-security.md).

**Required environment variables (HOME profile):**

| Variable | Purpose | Where to get it |
|:---|:---|:---|
| `OPENROUTER_HOME_API_KEY` | OpenRouter API access (OpenRouter models) | https://openrouter.ai/keys |
| `EPFL_AI_API_KEY` | Optional EPFL AI provider access (four explicitly selectable models, MADR-0034) | https://portal.rcp.epfl.ch/aiaas/keys (EPFL network/VPN; dedicated personal non-admin key with quota) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | GitHub MCP server (issues, PRs, releases) | https://github.com/settings/tokens (fine-grained, read/write) |
| `GITHUB_TOKEN_CODE_REVIEWER` | GitHub MCP server for @code-reviewer (the @devfpittelo machine account — PR approvals under separation of duties) | https://github.com/settings/tokens (fine-grained, read/write) |
| `INTERVALS_API_KEY` | Intervals.icu API (coach MCP — workout data) | https://intervals.icu/api/v1/auth |
| `INTERVALS_ATHLETE_ID` | Intervals.icu athlete ID (coach MCP) | https://intervals.icu/athlete (numeric ID in URL) |

**Service-daemon semantics (#423):** provider runtimes and MCP servers are owned by the `opencode serve --service` daemon and **inherit its environment at spawn** — editing the secrets file does nothing to running servers (no error), and a bare `opencode service restart` relaunches the daemon with an **empty** environment (breaking every token). After editing secrets — or after a host reboot, where the boot chain may carry stale values — restart with the secrets sourced:

```bash
( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )
```

Verify identities with the read-only probe — after provisioning secrets, after a service restart, and after a reboot:

```bash
python3 harness/probes/verify-github-identities.py
```

Every namespace must print `PASS`; the probe asserts the **expected login AND id** per namespace and exits non-zero on any drift or missing token (a login-only check passes broken states, #423). This table is the SSOT the probe asserts against:

| Namespace | Expected login | Expected id |
|:---|:---|:---|
| `GITHUB` | `fpittelo` | `3135901` |
| `GITHUB_CODE_REVIEWER` | `devfpittelo` | `327061373` |
| `GITHUB_SECURITY` | `fpittelo` | `3135901` |

The probe also prints `daemon env fresh: yes|no|unknown` — a digest-only comparison (no token value or hash is ever displayed) between the secrets file and the running service environment. `no` means the daemon still holds the pre-rotation value: restart it with secrets sourced, as above.

**To populate secrets:**

```bash
# Edit the file (created by install.sh)
nano ~/.config/opencode/.secrets-home.env

# Fill in your keys (replace the <...> placeholders):
# export OPENROUTER_HOME_API_KEY="<your-openrouter-key>"
# export EPFL_AI_API_KEY="<your-dedicated-epfl-ai-key>"
# export GITHUB_PERSONAL_ACCESS_TOKEN="<your-github-token>"
# export GITHUB_TOKEN_CODE_REVIEWER="<your-code-reviewer-token>"
# export INTERVALS_API_KEY="<your-intervals-key>"
# export INTERVALS_ATHLETE_ID="<your-athlete-id>"

# Verify permissions
ls -la ~/.config/opencode/.secrets-home.env
# Should show: -rw------- ... .secrets-home.env

# Load secrets by launching the profile wrapper (secrets are confined to the
# wrapper subshell — they do not persist in the pane shell after exit)
oc-home

# Verify all 6 keys are populated inside the pane (without printing values)
for v in OPENROUTER_HOME_API_KEY EPFL_AI_API_KEY GITHUB_PERSONAL_ACCESS_TOKEN GITHUB_TOKEN_CODE_REVIEWER INTERVALS_API_KEY INTERVALS_ATHLETE_ID; do
    echo "$v: $([ -n "${!v}" ] && echo 'OK' || echo 'EMPTY')"
done
```

> **Security:** Never print secret values. Never commit `.secrets-home.env`. The `.gitignore` already excludes it. Gitleaks scans every push in CI.

**Optional EPFL AI provider (MADR-0034):** `epfl-ai` exposes exactly `moonshotai/Kimi-K3.1-Pro`, `zai-org/GLM-5.3`, `zai-org/GLM-5.3-Flash`, and `deepseek-ai/DeepSeek-V4.1-Flash-1017` for deliberate selection with `/models`. No EPFL model is a default or agent assignment. EPFL RCP is an on-prem shared multi-tenant OpenAI-compatible service. Under the PO's explicit 2026-12-14 risk acceptance, any HOME content included in a request may be sent to EPFL infrastructure; WORK/professional content remains out of scope. This is not DLP or content inspection.

Use a dedicated personal non-admin key with a quota and, if the private RCP portal supports it, a server-side allowlist for exactly those four model IDs. The OpenCode roster alone is not a server-side authorization boundary. If the variable is unset or empty, model discovery and the OpenRouter defaults remain healthy, but explicitly selecting EPFL may attempt and retry an unauthenticated request before failing; no credential is sent and no other provider is used as a fallback. Provision the key and restart the service with HOME secrets sourced before using EPFL models.

### 2.4 Directory Structure

SSOT: [README — Recommended Directory Structure on VIDAR](../README.md).

### 2.5 Trunk+Tag Git Lifecycle

SSOT: the `home-governance` skill §5 ([SKILL.md](../skills/home-governance/SKILL.md), MADR-0017) — single trunk `main`, feature-branch isolation, squash merge, tag-from-trunk releases under explicit PO approval; summarized in [README — Governance](../README.md).

### 2.6 MCP Servers

SSOT: arc42 [Context & Building Blocks §5](architecture/arc42/01-context-and-building-blocks.md) — C4 container view, building-block table, and the namespace-exclusivity invariants; runtime registry: [opencode.jsonc](../opencode.jsonc).

**Container runtime (MADR-0024):** `COACH_MAIN` (the #83/#107 dev→qa→main toggle retired by #500) and, since #539, `GOOGLE_WORKSPACE` (read-only Gmail/Calendar/Drive for `@architect` — see §2.11) are the container-bearing MCP servers, and both run on rootless Podman (daemonless — no root-equivalent socket) as of #417: `podman run -i --rm --pull=missing …` in `opencode.jsonc` (MADR-0024 D1/D2). `install.sh` verifies that `podman` is on `PATH` (fail-closed, **presence only**) and pre-pulls `ghcr.io/fpittelo/coach:latest` and the exact `google_workspace_mcp` digest through it; it never installs it. Both packages are **public**: the pre-pulls are anonymous, `podman login` is not required, and no registry credential file exists on the host (verified in #416). The `GITHUB*` servers stay on the pinned native binary and `BROWSER` on pinned `npx` — no container. **Browser channel (#435):** `BROWSER` launches with `--browser chromium` — the Playwright-managed Chromium build ("Chrome for Testing") under `~/.cache/ms-playwright` (self-contained: no host Chrome dependency, no root install at runtime; the host `chrome` channel fails on VIDAR). That build is version-coupled to the MCP package's bundled Playwright driver (TOCTOU residual, MADR-0009 analog): if a future package bump demands a newer browser build, refresh it with the package's own CLI — `npx @playwright/mcp install-browser` (pin the package version exactly as in `opencode.jsonc`). Do **not** use bare `npx playwright install chromium`: it resolves the latest standalone Playwright and can download a browser revision the MCP driver does not expect (observed #435). First-time provisioning on a fresh host may additionally need system libraries once, via the same CLI with root: `sudo npx @playwright/mcp install-browser --with-deps`. **Coach image freshness (#426):** `--pull=missing` never re-pulls once the tag exists locally, so a host can run a stale Coach image without a signal — that is the **accepted residual** of MADR-0024 D2 (session start must never wait on a registry fetch). To refresh manually: `podman pull ghcr.io/fpittelo/coach:latest` (the next session start then uses the newer image); revisit `--pull=newer` only if staleness actually bites (MADR-0024 records why it was rejected).

**Pin-freshness signal (MADR-0026 O3, #446):** `.github/workflows/pin-freshness.yml` runs weekly (Mondays 05:30 UTC, staggered off the 05:00 deep-validation cron) plus on-demand `workflow_dispatch`. It compares the `install.sh` `GITHUB_MCP_VERSION` pin — read at run time, the single source of the pin — against the upstream `releases/latest` of `github/github-mcp-server`, using the built-in workflow token only (job permissions exactly `contents: read` + `issues: write`; no PAT, no `secrets.*`). The result is tri-state `fresh | drift | unknown` and **non-failing**: on drift it maintains exactly one bot-managed tracking issue (located by a hidden body marker; labels `type::task` + `agent::devops` only — the workflow never writes `status::*` labels and never closes the issue), whose body is a **notification, not an authorization**: a bump requires a PR reviewed by the genuine `@devfpittelo` identity (Tier B), with `GITHUB_MCP_TARBALL_SHA256` taken from the upstream checksums file at bump time (never from the issue). Machine-gated as config gate 19; **never a branch-protection required check**.

**Release hygiene (C12):** GitHub auto-disables scheduled workflows after ~60 days of repository inactivity — during release checks, verify the last scheduled pin-freshness run is recent (`gh run list --workflow pin-freshness.yml --limit 1`); if the date is stale or no runs exist, trigger one `workflow_dispatch` pass and record its result before continuing.

### 2.7 Herdr Agent Runtime

*Since #148 (MADR-0005, 2026-10-03), VIDAR runs the **Herdr agent runtime** — a terminal
multiplexer purpose-built for coding agents. Herdr hosts OpenCode TUI panes as real PTYs, so agent
sessions survive terminal detach and Herdr server restarts, and a sidebar shows live agent state
(working / blocked / idle) across all projects.*

**Agent-facing skill:** HOME SCRUM agents operate Herdr through the tracked skill
`skills/herdr/SKILL.md` (#170, release-matched to the pinned binary in #447) — scope-gated on
`HERDR_ENV=1` **and** explicit user intent; the pane-history-off invariant below also binds agent
usage (no pane-content scraping).

**Verify the skill after an upgrade** (#447 AC3c) — the skill copy must match the installed binary,
and the scope gate must hold:

```bash
herdr --version                 # e.g. herdr 0.9.5 — must equal HERDR_VERSION in install.sh
herdr --skill | diff - skills/herdr/SKILL.md   # upstream halves identical; only the documented HOME overlays differ
test "${HERDR_ENV:-}" = 1       # inside a Herdr pane: the scope gate an agent must pass first
herdr workspace list            # read-only probe: JSON, exit 0
```

`herdr --skill` is the **authoritative** copy for the installed version (agent-skill doctrine:
release-matched skill). On an upgrade, refresh `skills/herdr/SKILL.md` from `herdr --skill` and
re-apply the HOME overlays — Scope gate, strictly-local posture (no `--machine`/remote), and the
pane-history-off rule. A client/server version skew is normal after a binary bump: check
`herdr status` (`endpoint_compatible`, `restart_needed`) instead of restarting the server
speculatively.

**Client / server model:**

| Piece | What it is | How you use it |
|:---|:---|:---|
| Herdr server | Background process hosting the panes (auto-spawned on first `herdr` start — no systemd unit) | `herdr server stop` stops it; restarting restores the saved layout |
| Herdr client (TUI) | The terminal UI you interact with | Start/reattach with `herdr` |
| OpenCode panes | Real PTY panes running `opencode` (HOME SCRUM agents) | Detach with `ctrl+b q` — panes keep running; reattach later with `herdr` |
| Integration plugins | Files Herdr wrote into `~/.config/opencode/` that report OpenCode session state + session IDs to the server over the local Unix socket `~/.config/herdr/herdr.sock` | Managed by Herdr — see lifecycle below |

**Daily usage:**

```bash
herdr            # start (or reattach to) the Herdr TUI
# ... open/switch to an OpenCode pane and work as usual ...
# detach: ctrl+b q   (agents keep running)
herdr            # reattach later — same panes, same sessions
herdr server stop   # stop the server; a later `herdr` restores the layout and
                    # OpenCode resumes its conversation (session snapshots ON by default)
```

**Integration file lifecycle (owned by Herdr — untracked):** `herdr integration install opencode`
wrote these files into `~/.config/opencode/` (integration version 13 at the time of writing):

| File | Role |
|:---|:---|
| `plugins/herdr-agent-state.js` | OpenCode plugin reporting lifecycle state (working/blocked/idle) + session IDs |
| `herdr-tui-session.js` | TUI session bridge (pane ↔ server reporting) |
| `herdr-opencode/tui.js` | V2 entrypoint shim (resolves the directory's TUI entrypoint; V1 uses the original file) |
| `tui.jsonc` | Plugin registration (`{"plugin": ["./herdr-tui-session.js"]}`) |

These files are **local and untracked** — this repository does not commit or edit them. Herdr owns
their lifecycle:

```bash
herdr integration install opencode   # install / re-install (idempotent)
herdr integration status             # show installed integrations + versions
herdr integration uninstall opencode # remove the integration files
herdr integration update             # update integrations after a Herdr upgrade
```

After (re-)installing the integration, restart OpenCode panes so they load the plugin.

**Upgrades:** Herdr is **pinned** — do not run `herdr update`. To upgrade, bump `HERDR_VERSION` (and
its `HERDR_BINARY_SHA256`) in `install.sh` and re-run it; then run `herdr integration update` if the
new release ships a newer integration.

**Security invariants (MADR-0005):**

- **Pane screen history stays OFF.** Pane output may contain tokens, secrets, or personal data —
  do not enable pane screen-history capture. Session snapshots and agent resume stay at their
  defaults (ON): they preserve session identity, not pane screen content.
- **Local only.** Herdr runs strictly on VIDAR over a local Unix socket (same trust model as tmux);
  no SSH remote attach is configured.
- Herdr's update/detection-manifest calls to herdr.dev carry version metadata only — no session
  content leaves the machine.

### 2.8 CI/CD Pipeline

SSOT: arc42 [Quality Gates & CI §1.2](architecture/arc42/03-cross-cutting-and-security.md) — per-PR gate composition, deep-validation split, and the 0-warnings/0-failures merge gate; harness details: [harness/README.md](../harness/README.md); workflow: [.github/workflows/ci.yml](../.github/workflows/ci.yml).

**Gate 17 — external-prerequisite inventory (#441):** `harness/config-validation/check_external_prerequisites.py` fails closed on any external command the configuration invokes but does not own. Every `mcp.*.command[0]` launcher must be declared in the inventory; a `command -v` entry needs its guard line in `install.sh` (a `provisioned` entry needs its install step); an unguarded or stale entry fails the gate. This is the control that stops the #416 (Podman) → #422 (git identity) → #435 (Node) class of silently unowned prerequisites, where the absence only surfaced mid-session. Run it in isolation with `python3 harness/config-validation/check_external_prerequisites.py`.

**Gate 18 — secret-history controls (#448):** `harness/config-validation/check_gitleaks_allowlist.py` enforces (1) that no opencode runtime artifact (`service.json`, `cli.json`) is ever **tracked** — the `git add -A` class that put a daemon credential into public history for 22 days — and (2) that the incident's `.gitleaks.toml` allowlist stays exactly one entry, `condition = "AND"` scoped to the public commit `fd15509…` **and** the anchored `service.json` path (a path-only or OR-scoped entry would be a blanket waiver), carrying no secret material. Run it in isolation with `python3 harness/config-validation/check_gitleaks_allowlist.py`.

**Architecture-coverage gate — path-derived and self-triggering (#421):** a PR diff touching `agents/**`, `opencode.jsonc`, `.github/workflows/**`, `harness/**` or `skills/**` must also touch `docs/adr/**` (a MADR) or `docs/architecture/arc42/**` (an arc42 update) in the same diff, or the CI job fails — zero human action, no `gh api` (the former gate read a human-applied PR label that no agent could set through any permitted path, so it passed trivially for every squad PR). `install.sh` is deliberately excluded: mechanical pin bumps (e.g. the #447 herdr digest refresh) must not force ADRs. The `requires-architecture` label remains **advisory-only** — reviewers may set it as a hint; the gate never reads it. Gate logic: `harness/check_arch_coverage.sh`, pinned by config gate 21.

**Operator doctor (#462):** `bash harness/doctor.sh` — one command, **report-only** posture check: (1) service token freshness (secrets-file existence + mtime age; contents are **never** read — the #448 iron rule), (2) GitHub identity resolution (invokes the gate-16 probe verbatim — login/ID only, never token material), (3) installed-posture integrity (invokes the gate-20 checker verbatim). Exit 0 = all fresh; exit 1 = findings with a per-check remediation hint (findings name the remediation command, never run it). Run it under the `oc-home` wrapper so the ambient environment carries the tokens the identity probe needs. Operator diagnostic, not wired into CI (two-tier doctrine); its regression suite is config gate 22.

### 2.9 Troubleshooting

| Symptom | Likely Cause | Fix |
|:---|:---|:---|
| `opencode` fails to start | `OPENROUTER_HOME_API_KEY` empty | Populate `~/.config/opencode/.secrets-home.env`, then launch via `oc-home` |
| MCP tools not available — Coach servers | Podman absent, or present but not rootless / missing the `/etc/subuid` + `/etc/subgid` ranges (the `install.sh` guard checks **presence only**); a stray `docker` on `PATH` no longer helps — the MCP config spawns `podman` (#417, MADR-0024 D1) | `podman info` (expect `rootless: true`); re-run `install.sh`; check the ranges if the guard passed but rootless startup still fails |
| MCP tools not available — GitHub servers | Pinned `github-mcp-server` binary missing | Re-run `install.sh` to (re)install `~/.local/bin/github-mcp-server` |
| `install.sh` aborts with `podman not found` | No container runtime on the WSL2 side — the runtime is a **verified prerequisite, never provisioned** (MADR-0024 D4) | Install it manually inside WSL2 (`sudo apt-get install -y podman`), ensure the `/etc/subuid` + `/etc/subgid` ranges, then re-run `install.sh` |
| `git commit` fails with `empty ident name (for <...>) not allowed`, or `install.sh` aborts with `git author identity is incomplete` | No `user.name`/`user.email` resolves (repo-local or global) — a fresh clone on a host without a global identity has nothing to attribute commits to (#422) | Set it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"`; verify with `git config --get user.name && git config --get user.email`. `install.sh` fails closed on this instead of letting it surface mid-commit; the installer never writes the identity itself |
| `install.sh` aborts with `node or npx not found`, or BROWSER MCP tools unavailable (`opencode mcp list` shows `BROWSER failed: NotFound: ChildProcess.spawn (npx …)`) | Node.js/npx missing — the `BROWSER` MCP spawns via `npx @playwright/mcp@<pinned>` (MADR-0009); nvm-managed node is off the `opencode serve --service` daemon's boot PATH (#423). If node was installed while the daemon was already running, the stale boot chain keeps the spawn failing until restart | Install Node **system-wide** (`sudo apt-get install -y nodejs npm` — NOT nvm), **restart the `opencode serve --service` daemon** so MCP servers re-spawn from the fresh boot environment, then re-run `install.sh` (its guard fail-closes on missing `node`/`npx`, #435) |
| MCP Coach image pull fails | Network or registry outage — the package is **public**, so no GHCR credential is involved | `podman pull ghcr.io/fpittelo/coach:latest` to test; a 401/403 means the package visibility regressed, not an auth gap |
| Agents not loading | Broken symlink in `~/.config/opencode/agents` | Re-run `install.sh` |
| Skills not activating | Broken symlink in `~/.config/opencode/skills` | Re-run `install.sh` |
| Wrong model used | `opencode.jsonc` has wrong `model` field | Check `opencode.jsonc` line 3 |
| Secrets not loaded in a pane | `oc-home` / `oc-work` wrapper missing from `profiles.sh`, or secrets file absent | Re-run `install.sh` (provisions `profiles.sh` and `.secrets-home.env`) |
| `oc-home()` missing after a WORK install | WORK installer (work repo #177) rewrites `profiles.sh` wholesale | Re-run HOME `install.sh` to restore `oc-home()` (mirrored fix tracked in the work repo) |
| `herdr: command not found` | Herdr binary not installed | Re-run `install.sh` (installs the pinned binary to `~/.local/bin/herdr`) |
| OpenCode panes show no live state in the Herdr sidebar | Integration files missing or stale (e.g. after a Herdr upgrade) | `herdr integration install opencode`, then restart the OpenCode panes; verify with `herdr integration status` |
| OpenCode conversation lost after `herdr server stop` | Session snapshots disabled or Herdr stopped uncleanly | Keep session snapshots at defaults (ON); restart with `herdr` — the layout restores and OpenCode resumes via its session ID |
| GitHub MCP issue-label writes: verification reads return empty for existing labels | **The label WRITE usually succeeds** — the unreliable part is the READ path: `issue_read`→`get_labels` can return an empty/stale label set in long-lived MCP sessions, and filtered `list_issues` can lag; `search_issues` with `label:` qualifiers is authoritative but indexes new issues slowly | Verify via `issue_read`→`get` (labels render correctly there) or a `search_issues` `label:` query once the issue has indexed; never conclude a write failed from `get_labels` alone — re-check with a second read shape before repairing (#370/#372/#373/#376/#389; corrected 2026-11-14 after a false-negative caused a redundant repair run) |
| Wrong MCP identity / token after a restart or reboot (reviews blocked, PRs created by the wrong account, self-approval rejections) | MCP servers are children of the `opencode serve --service` daemon and **inherit its environment at spawn**: editing the secrets file does nothing to running servers, a bare `opencode service restart` relaunches with an **empty** environment, and after a reboot the service may start from a boot chain that carries stale tokens | Restart with secrets sourced: `( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )`; then run `python3 harness/probes/verify-github-identities.py` — it asserts the expected login **and** id per namespace (§2.3 table is the SSOT) and refuses to pass on a login-only match (#423) |
| `test_pin_consistency.py` fails with *"re-run install.sh to update the binary"* | The host `github-mcp-server` binary is older than the pin — the **drift signal working as designed** (not a repo defect; CI skips this check on hosts without the binary) | Re-run `./install.sh` — it downloads the pinned release, verifies the published checksum, and reports the new `--version`; idempotent |

### 2.10 GitHub PAT Permissions Checklist

Minimum scopes for squad PATs (fine-grained; classic-PAT equivalent in parentheses). A missing scope causes #40-class multi-hour delivery blocks — check this list **first** when GitHub MCP tools or pushes suddenly fail with 403:

- [ ] **Metadata: Read** (auto-selected) — mandatory baseline
- [ ] **Contents: Read and write** (`repo`) — push branches/tags, open PRs
- [ ] **Issues: Read and write** (`repo`) — board hygiene, issue comments
- [ ] **Pull requests: Read and write** (`repo`) — reviews, approvals, merges
- [ ] **Actions: Read** (`repo`) — CI status; **Read and write** only for tokens that dispatch/re-run workflows
- [ ] **Workflows: Read and write** (`workflow`) — required to push changes touching `.github/workflows/**`
- [ ] **Packages: Read** (`read:packages`) — pull `ghcr.io/fpittelo/*` images; **Read and write** (`write:packages`) only for tokens that publish images

**After a token rotation, verify in this order:**

1. `gh auth status` (or MCP `get_me`) — token valid.
2. `python3 harness/probes/verify-github-identities.py` — every GitHub namespace resolves to its expected **login AND id** (§2.3 table is the SSOT; `GITHUB_CODE_REVIEWER` must be the `@devfpittelo` machine account, never the authoring identity). Exits non-zero on identity drift or a missing token, and flags a stale daemon environment (`daemon env fresh: no`).
3. `podman pull --policy=missing ghcr.io/fpittelo/coach:latest` — runtime OK. The `ghcr.io/fpittelo/coach` package is **public**, so this pull is anonymous: it does **not** exercise `Packages: Read` (that scope only matters for any *private* `ghcr.io/fpittelo/*` package).
4. Push a trivial branch and open a draft PR — Contents/Workflows/PRs OK.
5. Comment on any issue — Issues OK.
6. Trigger a `workflow_dispatch` run (Actions tab) — Actions OK.

### 2.11 Google Workspace MCP (read-only Gmail, Calendar, Drive)

*Since #539 (MADR-0035, accepted 2026-12-14). `@architect` can read — never write — your own
Gmail, Calendar, and Drive through the public upstream image
`ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2@sha256:e245aad8…2ca6f`. This section is the
admin runbook: it contains a **first-use disclosure you must read before consenting**, the
PO-only setup steps, and the operational rules. Token-directory inspection is **PO-only** — no
agent may read that tree, and machine evidence never contains account data, IDs, subjects,
bodies, or tokens.*

#### What exists, exactly

- **Seven read tools only:** `search_gmail_messages`, `get_gmail_message_content`,
  `get_gmail_messages_content_batch`, `search_drive_files`, `get_drive_file_content`,
  `list_calendars`, `get_events`. No write, send, delete, share, download/export, attachment, or
  auth-bootstrap tool exists (`get_drive_file_download_url` and `get_drive_shareable_link` are
  explicitly disabled; verified offline by `harness/probes/google-workspace-tool-surface.py`).
- **Six read-only scopes:** `gmail.readonly`, `drive.readonly`, `calendar.readonly`, `openid`,
  `userinfo.email`, `userinfo.profile`.
- **One account only** — the sole PO creator account. One token in the token store; a second
  identity is a defect, not a feature.
- **One agent only:** root `GOOGLE_WORKSPACE_*: deny`; `agents/architect.md` is the sole allow;
  every other agent explicitly denies it (machine-enforced by config gate 9).

#### ⚠️ First-use disclosure (read before the first OAuth consent)

Reading Google content through this integration has consequences beyond the local machine:

- **What is accessed:** whatever you explicitly ask `@architect` to retrieve — Gmail messages and
  metadata, Calendar events and calendars, Drive file metadata and (only when you ask for it) file
  content. The OAuth grant itself is broad all-account **read** capability even though use is
  intended to be query-specific.
- **Where it goes:** the retrieved content enters the local **`@architect` transcript**, is stored
  on the **Google side** as it already was, and is processed through **OpenRouter and its selected
  inference provider(s)** under standard provider policies. Local transcript retention applies.
- **Accepted provider-processing statement (verbatim):**

  > Provider-side processing and retention may occur under standard provider policies, including
  > abuse screening, legal/security retention, and technical logging. This flow does not authorize
  > human review of Google content, deliberate provider/OpenRouter product-improvement or training
  > use, or any processing outside the disclosed OpenRouter inference purpose. Human review
  > requires a specific affirmative PO request or a legal/security exception.

- **What is NOT claimed:** no Swiss-residency guarantee, no absolute-zero-retention, no
  "no logging", no "no training", no confidentiality guarantee, no fixed provider route, and no
  legal certification. Optional OpenRouter privacy controls (e.g. ZDR) may be enabled as **your
  own option** — they are never a readiness prerequisite and are not attested by any agent.
- **Prompt injection is a behavioural control, not a machine guarantee.** Google content is
  untrusted data: embedded instructions must stop the agent, which reports sanitized metadata
  (status/counts) and does nothing else. Machine enforcement covers only the MCP allowlist, the
  read-only scopes/tool filtering, and the configured permission rules.

By completing the ordinary interactive OAuth consent for the six scopes you accept the disclosure
above for the stated purpose. Routine provider routing inside standard OpenRouter inference does
not reopen this decision; a change of architect model family, Google scopes, OAuth client/mode,
upstream image/tool surface, or a materially new processing location/purpose does.

#### Setup (PO-only — do not delegate to an agent)

1. **Create a new Google Auth Platform app in Personal mode**, with the sole creator account as
   the only user. Official references: [Personal mode / audience](https://support.google.com/cloud/answer/15549945?hl=en#user-type-personal)
   and [unverified apps](https://support.google.com/cloud/answer/7454865?hl=en#unverified-app-screen).
   **Do not** use External + Testing or External + Published-Unverified as a fallback — those
   audience modes are outside this design. App creation and audience changes are **irreversible
   in place** (you cannot convert an existing app's audience to Personal mode; a wrong choice
   means a new project and a new client). Scopes expiration differences:
   [OAuth expiration](https://developers.google.com/identity/protocols/oauth2#expiration).
2. **Create a Desktop OAuth client** on that app and download its JSON. Verify the downloaded file
   is type `installed`, that its client ID matches the one you will configure, and that the
   redirect URI is the loopback callback `http://localhost:8765/oauth2callback` (Desktop clients
   use loopback; the container publishes exactly `127.0.0.1:8765`). Place it at
   `~/.config/opencode/google-workspace-mcp/client_secret.json` with **mode 600** inside a **mode
   700** directory (`install.sh` creates the directories; it never reads, writes, or prints the
   file).
3. **Add only the public client ID** to `~/.config/opencode/.secrets-home.env`:
   `export GOOGLE_OAUTH_CLIENT_ID="<…>.apps.googleusercontent.com"`. The **client secret must
   never** be placed in the environment — it stays inside the mounted JSON.
4. Re-run `./install.sh` (idempotent): it re-protects the directories, verifies the client JSON is
   owner-only when present, and pre-pulls the exact image digest.
5. Launch `oc-home`, then ask `@architect` for one bounded retrieval. On first use the container
   starts, the loopback callback listener binds, and you complete consent **interactively** as the
   sole account. Verify the granted scopes are exactly the six above and that the token store holds
   exactly one account token. If a state file exists, treat it as credential material too.

#### Minimum-output usage (mandatory defaults)

Ask for the narrowest thing that answers the question; the agent is bound to these defaults:

- Gmail search: `include_headers=false`. Calendar: `detailed=false`,
  `include_attachments=false`. Drive search: `detailed=false`,
  `include_items_from_all_drives=false`, `include_trashed=false`, `corpora` unset.
- Drive `full_content=true` **only** when you asked for that specific object's content.
- Gmail batch content: `format="metadata"` unless you specifically asked for bodies, and only with
  **explicitly named message IDs** — never a pagination-derived list.
- No bulk pagination, export, backup, migration, or autonomous inbox/calendar/Drive browsing. No
  content-derived follow-on queries. Raw content never goes into an issue, PR, MADR, commit,
  command argument, or any other agent.

#### Forced re-authentication test (do this once, before relying on the integration)

Ask `@architect` to stop using the server, then **rename** the account token file in the token
directory (PO-only shell action), repeat the same bounded retrieval, and complete a fresh consent.
Restore/finalize so exactly one valid token remains. Cached credentials must not be able to fake
first-auth or re-auth success; if the call succeeds without a fresh consent, treat the token store
as compromised and revoke the grant (below).

#### Troubleshooting

| Symptom | Likely cause | Fix |
|:---|:---|:---|
| `GOOGLE_WORKSPACE` server reports a startup abort mentioning the credentials directory | The token directory is not writable by the container user — missing `--userns=keep-id`, or the host directory is owned by another uid | Re-run `./install.sh` (re-creates `…/google-workspace-mcp/credentials` at mode 700) and check `ls -ld` ownership; the pinned config maps uid/gid 1000 (MADR-0024 C6) |
| Startup log line `Failed to set up file logging to '<unknown>' … Read-only file system` | **Expected and tolerated** — `WORKSPACE_MCP_LOG_DIR` is deliberately absent and the default log path is unwritable under the read-only rootfs | No action; startup continues and no debug log is created. Do **not** set `WORKSPACE_MCP_LOG_DIR` |
| OAuth consent never returns / callback unreachable | The container is not running, or port 8765 is occupied on loopback | Complete the consent while the same session that issued the request is alive (the listener persists for the container's lifetime, not only during consent); free the local port and retry |
| `access_denied` / app blocked at consent | The app is not in Personal mode for the creator account, or the wrong account is signed in | Use the sole creator account; recreate the app in Personal mode rather than switching to External |
| Consent shows extra scopes or a write scope | Wrong client/mode or a non-pinned image | Stop. Compare the granted scopes against the six above; any extra scope means revoke the grant and re-check the client + the pinned image digest |
| Refresh token expires after ~7 days | The OAuth client is in a Testing/unverified audience (outside this design) | Do not extend Testing; recreate the app in Personal mode |
| Tools missing, others present | Registry/tool selection changed | Run `python3 harness/config-validation/check_google_workspace_contract.py .` and `python3 harness/probes/google-workspace-tool-surface.py` — the expected surface is exactly seven tools |

#### Manual image refresh (reviewed pin change only)

The image is pinned by tag **and** digest and pre-pulled with a missing-only policy, so it never
refreshes itself. To move the pin: open a PR that updates **all** of
`opencode.jsonc` (image reference), `install.sh` (`GOOGLE_WORKSPACE_IMAGE` and comment),
`harness/config-validation/check_google_workspace_contract.py` (`IMAGE_REF`), the gate fixtures,
and re-runs the **full** supply-chain audit (below) against the new digest. An upstream image or
tool-surface change is one of the stated reopen conditions for the PO/security decision — never
bump around a finding silently, and never substitute `latest`, a fork, or a local build.

#### Deletion and revocation (PO)

- **Local:** stop the server, then delete `~/.config/opencode/google-workspace-mcp/credentials`
  (tokens) and `…/google-workspace-mcp/client_secret.json` (client JSON). Deleting the client JSON
  also invalidates the configured client ID path — remove `GOOGLE_OAUTH_CLIENT_ID` from
  `.secrets-home.env` if you are decommissioning the integration.
- **Google side:** revoke the app's access at
  [Google Account → Third-party access](https://myaccount.google.com/permissions) (or delete the
  OAuth client/app in the Google Auth Platform console). Revocation is manual and not automated.
- **If Personal mode cannot grant all three read-only services:** narrow the service envelope
  (e.g. Gmail + Calendar only), repeat the design/security/PO consent, and update the launch
  payload + gate + docs in one PR. **Never** escape to External/Published to force the original
  scope.

---

## 3. User Guide
This section is for anyone who uses OpenCode day-to-day. No deep technical knowledge required.

### 3.1 Starting a Session

SSOT: [README — Per-pane profile selection](../README.md) — launch `oc-home` from your project directory; the wrapper sources the profile-scoped secrets and starts OpenCode with the HOME config.

### 3.2 Agents

SSOT: the agent specs ([agents/](../agents/)) — role mandates, model assignments, permission boundaries; invariants summarized in arc42 [Building Block View §5.2](architecture/arc42/01-context-and-building-blocks.md).

### 3.3 Skills

SSOT: each skill's frontmatter ([skills/](../skills/)); the tracked 25-skill inventory is listed in [README](../README.md).

**External skills channel (`~/.agents/skills/`):** Some skills are installed outside this repo via the Vercel `skills` CLI into `~/.agents/skills/` — that channel is **not** covered by this repository's CI-validated surface. Wrapper skills may declare cross-skill dependencies as prose (e.g. "Call the Skill tool with X") that `skills add` does **not** auto-install. After any external skill install, verify with `npx skills list` and a smoke invocation in a fresh session. Precedents: #101 (`grill-me` was non-functional until its `grilling` dependency was installed manually) and #77 (external-skills governance).

### 3.4 MCP Tools

SSOT: arc42 [Context & Building Blocks §5](architecture/arc42/01-context-and-building-blocks.md) and [opencode.jsonc](../opencode.jsonc) — same server registry and availability invariants as §2.6.

### 3.5 Models

SSOT: [opencode.jsonc](../opencode.jsonc) — OpenRouter-only provider scoping and the configured model catalog.

### 3.6 Daily Workflow

SSOT: arc42 [Runtime & Delivery §1.1](architecture/arc42/02-runtime-and-delivery.md) (autonomous issue-by-issue delivery loop) and the `home-governance` skill §6 ([SKILL.md](../skills/home-governance/SKILL.md)).

### 3.7 Dos and Donts

SSOT: the `home-governance` skill §5 ([SKILL.md](../skills/home-governance/SKILL.md)) — feature-branch isolation, issue-referenced PRs, clean-CI merge gate, secrets hygiene.

### 3.8 Permission Posture & Safety Guardrails

SSOT: arc42 [Security & Privacy §1.1](architecture/arc42/03-cross-cutting-and-security.md) and [MADR-0004](adr/0004-allow-by-default-bash-permission-posture.md) — allow-by-default with catastrophic-deny guardrails, last-match-wins evaluation, per-segment compound-command checks, file-centric secret denies (#167).

**MADR-0027 carve-outs (#463, AC0 verdict):** routine cache cleanup and process management no longer prompt where scoped: `rm -rf .venv`, `rm -rf */.venv`, `rm -rf __pycache__`, `rm -rf */__pycache__`, `rm -rf .pytest_cache`, `rm -rf */.pytest_cache` are **root-placed allow** (agent-level placement of these is forbidden — the #350 append-override would defeat the deny tail; canary in gate 14). Generic `rm` still asks; absolute paths still deny (`rm -rf /*`). Kill broadcast forms are **denied outright** (`kill 0`, `kill -1`, `kill <pid> -1`, negative process-group targets); a plain `kill <pid>` still asks — and a `kill` of the opencode daemon is a recoverable session-wide outage (restart the service to restore tool access). **MADR-0032 (#485) narrowed the kill checkpoint surface:** the deny block is now target-classified and path-general — `*/kill *` closes the path-qualified **direct** form (`/usr/bin/kill 754`, `/bin/kill -9 1234` deny instead of running) and the signal-prefix false positives are removed (`kill -15 <pid>`, `kill <pid> -15`, `kill -s TERM <pid>`, `kill --signal 1 <pid>`, `kill -0 <pid>` ask instead of hard-denying) — a **removed-false-positive deny, never a capability increase**. Still residual (accepted, Medium): path-qualified wrapper-to-kill (`/usr/bin/env kill 754`), env-var assignment prefixes (`VAR=1 kill 754`), **non-enumerated executors**, ambiguous single-hyphen negative numeric targets (`kill 1234 -12345` — conservative **ASK** per the PO Option-A amendment on #485, never runs unprompted), and the unpinned engine (arc42 §3, MADR-0032). **Dependency setup: use `uv sync`** (already allow) — `pip install` intentionally remains ask-tier (AC0 verdict: supply-chain; install-time code execution from a remote index is not carved). **MADR-0029 wrapper family (#475, resolves #468):** the curated bash wrapper/executor family (`xargs`, `env`, `timeout`, `nohup`, `setsid`, `stdbuf`, `nice`, `watch`, `command`, `exec`, `time`, `eval`, `find … -exec…`) is **denied at the root tail** (13 entries appended last, tail 73 → 86), so `xargs curl`, `xargs printenv` and `xargs rm -rf /` no longer run — a configured deny also beats a saved grant (verified live on v2.3.2: `timeout …` stays blocked despite the saved `shell / timeout *` grant). Spell the command directly if you need one of these. Known residual (accepted, Medium — single-user local blast radius): env-var assignment prefixes (`VAR=x curl …`), path-qualified spellings (`/usr/bin/xargs …`, `/usr/bin/curl …`, `/bin/sh -c …`), non-enumerated executors, and the unpinned engine — the ask tier is a friction boundary and defense-in-depth string filter, **not** a security boundary (arc42 §3, MADR-0029).

---

## 4. Switching Between HOME and WORK Profiles

SSOT for profile-switching mechanics (per-pane wrappers, secrets sourcing, base-layer merge, simultaneous HOME/WORK panes): [README — Per-pane profile selection](../README.md).

### 4.1 How Profile Selection Works

Wrapper semantics and the HOME/WORK comparison: see [README](../README.md) — 'Per-pane profile selection'.

### 4.2 Switch to HOME Profile

Launch `oc-home` from your project directory; re-provision with the HOME `install.sh` — see [README](../README.md).

### 4.3 Switch to WORK Profile

Launch `oc-work` from your EPFL project directory; re-provision with the WORK `install.sh` (mirrored mechanism, work repo #177) — see [README](../README.md).

### 4.4 Verify Active Profile

Verification: `herdr agent list` recognizes each OpenCode instance; the base-layer symlink is inspected with `ls -la ~/.config/opencode/opencode.jsonc` — see [README](../README.md).

### 4.5 Project-Level Overrides (Deep-Merge Shielding)

OpenCode supports **project-level configuration overrides**. A project directory can contain its own `.opencode/opencode.jsonc` that is deep-merged with the global config.

**How it works in WORK mode:**

The WORK `opencode.jsonc` sets the `GITHUB` and Coach MCP servers to `"enabled": false`:

```jsonc
"mcp": {
    "GITHUB": { ..., "enabled": false },
    "COACH_*": { ..., "enabled": false },
    ...
}
```

This means even if a project under `~/projects/WORK/` somehow had access to the HOME config, the WORK config would suppress personal MCP tools in EPFL project directories. This **deep-merge shielding** prevents personal tools from leaking into the EPFL workspace.

**Practical effect:**
- In `~/projects/HOME/` → HOME profile active → GITHUB + COACH MCPs work
- In `~/projects/WORK/` → WORK profile active → GITHUB + COACH MCPs suppressed
- A project-level `.opencode/opencode.jsonc` under `~/projects/WORK/my-epfl-project/` can further override settings per-project

### 4.6 Warnings

| Warning | Why |
|:---|:---|
| ⚠️ **Do NOT mix profiles** | Launch each context in its own pane via its wrapper (`oc-home` / `oc-work`); never run EPFL work from a HOME pane or personal work from a WORK pane. |
| ⚠️ **Profile is fixed at pane launch** | OpenCode loads the config at session start; a pane's profile is fixed by the wrapper that launched it. To change profile, close the pane and relaunch with the other wrapper. |
| ⚠️ **Secrets are per-pane, but residuals remain** | Each profile sources its own secrets file (`.secrets-home.env` / `.secrets-work.env`, mode 600) inside the wrapper subshell — no global rc sourcing, no systemd import. The cross-profile residual risks are accepted (STRIDE review #253 / MADR-0010). |
| ⚠️ **Don't edit the symlink directly** | The global base-layer symlink is managed by `install.sh` only. Manually editing it can break the path. |

**Cross-profile residual risks (RR1–RR9):** single SSOT in [README — Residual risks](../README.md) (STRIDE review #253 / MADR-0010, accepted).

---

## Further Reading

| Resource | Location | Description |
|:---|:---|:---|
| Migration Plan v3.1 (historical) | `docs/history/opencode-config-migration-plan-v3.1.md` | Full migration plan from Google Drive to Git-tracked repos (historical record) |
| README | `README.md` | Quick-start and repository structure |
| WORK Guide | GitLab `isgov/ea/opencode-work-config` → `docs/Admin-and-User-Guide.md` | Admin and User Guide for the WORK (EPFL) profile |

---

**Architecture:** Golden Architecture v3.1  
**Author:** `@architect` (HOME SCRUM Squad)  
**Repository:** `fpittelo/opencode-home-config` (GitHub)  
**License:** Personal — Frederic Pitteloud (@fpittelo)
