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

You run OpenCode by navigating to a project directory and launching a profile wrapper — `oc-home` for the HOME profile (see §4). The per-pane mechanism also defines `oc-work` for a second profile (WORK); it describes the mechanism of a second profile, not the current state of the HOME machine: only the HOME profile is installed there, and the WORK profile was removed (Product Owner confirmation, 2026-12-18, #595 and #596), including its files and its secrets file — the WORK configuration is not in use on any machine. Bare `opencode` is unsupported for secret-bearing work: it loads only the global base layer with no profile-scoped secrets. The agents then help you plan, code, review, and manage your work — all from your terminal.

---

## 2. Admin Guide

This section is for the person who sets up and maintains the OpenCode environment on a workstation (e.g., VIDAR).

### 2.1 Prerequisites

| Requirement | Details |
|:---|:---|
| **OS** | Linux (tested on Ubuntu/Debian) |
| **Shell** | `bash` (for `~/.bashrc` + `~/.profile` sourcing) |
| **Podman** | Rootless, on the **WSL2 side** — the runtime `install.sh` verifies fail-closed (**presence only**: a `command -v podman` check; it does not assert rootless mode or the subuid ranges) and never provisions ([MADR-0024](adr/0024-adopt-podman-as-the-local-container-runtime-for-mcp-servers.md) D4). The `INTERVALS` MCP container runs on it (`podman run -i --rm --pull=missing …`, MADR-0024 D1/D2 — #417). Requires `/etc/subuid` + `/etc/subgid` ranges for your user (`usermod --add-subuids 100000-165535 --add-subgids 100000-165535 <user>`) — without them rootless startup fails |
| **OpenCode CLI** | Installed at `~/.opencode/bin/opencode` (v1.18.29+) |
| **Git** | Installed and configured with SSH keys for GitHub. `install.sh` verifies fail-closed (**presence only**) that `user.name` and `user.email` resolve — repo-local or global, whatever git would use for a commit here — and never sets an identity itself (#422). A fresh clone without one fails every commit with `empty ident name (for <...>) not allowed`, so configure it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"` |
| **openssl** | Installed (required by `install.sh` to verify the pinned `@playwright/mcp` tarball integrity, #207) |
| **github-mcp-server installer prerequisites** | `curl`, `tar`, `sha256sum`, `python3`, `flock`, `unshare` (user namespaces for the isolated pre-activation tool-list check — fail-closed when unavailable). The installer is fail-closed on a missing command; it does not use `gh`. |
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
| 2 | Run the narrow `install-github-mcp.sh` installer — resolves the latest non-draft, non-prerelease release of `github/github-mcp-server`, verifies the tarball against the release checksums file, checks the tool lists of the three configured server commands against the committed inventory in an isolated sandbox, then activates atomically with a rollback copy and a 0600 local record (no version pin; idempotent equal-version no-op, never downgrades) | `~/.local/bin/github-mcp-server` |
| 3 | Install pinned `herdr` v0.9.5 binary — downloaded from the official Herdr release, SHA256-verified against the pinned release-asset digest (skipped if the pinned version is already installed) | `~/.local/bin/herdr` |
| 4 | Verify the pinned `@playwright/mcp` v0.0.83 registry tarball (SHA512 via `openssl`; read-only pin-time audit — nothing is installed, `npx` resolves the pinned version at session start) | npm registry (verification only) |
| 5 | Verify the container runtime (`podman`, fail-closed) and pre-pull the pinned Coach image (idempotent — `--policy=missing`) | `ghcr.io/fpittelo/coach:latest` (Podman, anonymous — public package) |
| 6 | Provision `profiles.sh` with the `oc-home()` wrapper (appended without clobbering `oc-work()`) | `~/.config/opencode/profiles.sh` |
| 7 | Create or migrate the profile-scoped secrets file (chmod 600, umask 077; a populated shared `.secrets.env` is migrated into it and removed) | `~/.config/opencode/.secrets-home.env` |
| 8 | Retire the legacy mechanism: remove `.secrets.env` sourcing from `~/.bashrc` / `~/.profile`, unset the systemd user environment (verified secret-free), remove the legacy `/AI_OS_ROOT` switcher | `~/.bashrc`, `~/.profile`, systemd user session |
| 9 | Install the narrow weekly systemd user timer (`opencode-github-mcp-installer.timer` + `.service`) that runs ONLY `install-github-mcp.sh` on a fixed weekly schedule and catches up a missed run (`Persistent=true`); no credential, no profile/config write, no OpenCode background-service restart | `~/.config/systemd/user/` |

The installer is **idempotent** — running it again will update the symlinks but will NOT overwrite existing secrets files (`.secrets-home.env`).

### 2.3 Secrets Management

Secrets mechanics (profile-scoped files, per-pane wrapper-subshell sourcing, bare-`opencode` restriction): SSOT is [README — Per-pane profile selection](../README.md) and arc42 [Security & Privacy §1.1](architecture/arc42/03-cross-cutting-and-security.md).

**Required environment variables (HOME profile):**

| Variable | Purpose | Where to get it |
|:---|:---|:---|
| `OPENROUTER_HOME_API_KEY` | OpenRouter API access (OpenRouter models) | https://openrouter.ai/keys |
| `EPFL_AI_API_KEY` | Optional EPFL AI provider access (four explicitly selectable models, MADR-0034) | https://portal.rcp.epfl.ch/aiaas/keys (EPFL network/VPN; dedicated personal non-admin key with quota) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | Owner PAT — `gh` CLI release publishing and label fallback, and the disabled `GITHUB` rollback entry (`GITHUB_OAUTH` uses interactive OAuth with no token) | https://github.com/settings/tokens (fine-grained, read/write) |
| `GITHUB_TOKEN_CODE_REVIEWER` | GitHub MCP server `GITHUB_CODE_REVIEWER` for @code-reviewer (the @devfpittelo machine account — PR approvals under separation of duties) | https://github.com/settings/tokens (fine-grained, read/write) |
| `INTERVALS_API_KEY` | Intervals.icu API (coach MCP — workout data) | https://intervals.icu/api/v1/auth |
| `INTERVALS_ATHLETE_ID` | Intervals.icu athlete ID (coach MCP) | https://intervals.icu/athlete (numeric ID in URL) |
| `ODOO_DATABASE_URL` | Odoo 20 database HTTPS base URL for the disabled-by-default official `ODOO` remote MCP server (`<database_url>/mcp`; no trailing slash, no real domain committed). OAuth tokens are **not** stored here — they belong to OpenCode's external credential store. Populate only after the staged activation prerequisites in §2.6 | Your Odoo database URL (e.g. `https://<your-odoo-instance>`) |

**Service-daemon semantics (#423):** provider runtimes and MCP servers are owned by the `opencode serve --service` daemon and **inherit its environment at spawn** — editing the secrets file does nothing to running servers (no error), and a bare `opencode service restart` relaunches the daemon with an **empty** environment (breaking every token). After editing secrets — or after a host reboot, where the boot chain may carry stale values — restart with the secrets sourced:

```bash
( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )
```

Verify identities with the read-only probe — after provisioning secrets, after a service restart, and after a reboot:

```bash
python3 harness/probes/verify-github-identities.py
```

Every checked identity must print `PASS`; the probe asserts the **expected login AND id** per credential and exits non-zero on any drift or missing token (a login-only check passes broken states, #423). Since #581 (MADR-0037) it checks the owner personal access token (used by the `gh` CLI and the disabled `GITHUB` rollback entry) and the reviewer server — the retired security-alert namespace is no longer probed. This table is the SSOT the probe asserts against:

| Credential / namespace | Expected login | Expected id |
|:---|:---|:---|
| `GITHUB_PERSONAL_ACCESS_TOKEN` (owner PAT) | `fpittelo` | `3135901` |
| `GITHUB_CODE_REVIEWER` | `devfpittelo` | `327061373` |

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
# export ODOO_DATABASE_URL="https://<your-odoo-instance>"

# Verify permissions
ls -la ~/.config/opencode/.secrets-home.env
# Should show: -rw------- ... .secrets-home.env

# Load secrets by launching the profile wrapper (secrets are confined to the
# wrapper subshell — they do not persist in the pane shell after exit)
oc-home

# Verify all 7 keys are populated inside the pane (without printing values)
for v in OPENROUTER_HOME_API_KEY EPFL_AI_API_KEY GITHUB_PERSONAL_ACCESS_TOKEN GITHUB_TOKEN_CODE_REVIEWER INTERVALS_API_KEY INTERVALS_ATHLETE_ID ODOO_DATABASE_URL; do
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

**Container runtime (MADR-0024):** the single `INTERVALS` server (the #83/#107 dev→qa→main toggle retired by #500) is the only container-bearing MCP server and run on rootless Podman (daemonless — no root-equivalent socket) as of #417: `podman run -i --rm --pull=missing …` in `opencode.jsonc` (MADR-0024 D1/D2). `install.sh` verifies that `podman` is on `PATH` (fail-closed, **presence only**) and pre-pulls `ghcr.io/fpittelo/coach:latest` through it; it never installs it. The `ghcr.io/fpittelo/coach` package is **public**: the pre-pull is anonymous, `podman login` is not required, and no registry credential file exists on the host (verified in #416). The `GITHUB*` servers stay on the shared auto-installed native binary (MADR-0038) and `BROWSER` on pinned `npx` — no container. **Browser channel (#435):** `BROWSER` launches with `--browser chromium` — the Playwright-managed Chromium build ("Chrome for Testing") under `~/.cache/ms-playwright` (self-contained: no host Chrome dependency, no root install at runtime; the host `chrome` channel fails on VIDAR). That build is version-coupled to the MCP package's bundled Playwright driver (TOCTOU residual, MADR-0009 analog): if a future package bump demands a newer browser build, refresh it with the package's own CLI — `npx @playwright/mcp install-browser` (pin the package version exactly as in `opencode.jsonc`). Do **not** use bare `npx playwright install chromium`: it resolves the latest standalone Playwright and can download a browser revision the MCP driver does not expect (observed #435). First-time provisioning on a fresh host may additionally need system libraries once, via the same CLI with root: `sudo npx @playwright/mcp install-browser --with-deps`. **Coach image freshness (#426):** `--pull=missing` never re-pulls once the tag exists locally, so a host can run a stale Coach image without a signal — that is the **accepted residual** of MADR-0024 D2 (session start must never wait on a registry fetch). To refresh manually: `podman pull ghcr.io/fpittelo/coach:latest` (the next session start then uses the newer image); revisit `--pull=newer` only if staleness actually bites (MADR-0024 records why it was rejected).

**GitHub MCP topology (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`; disabled `GITHUB` rollback entry — MADR-0035 #573, MADR-0036 #576, MADR-0037 #581, MADR-0038 #592):** `opencode.jsonc` declares **two enabled GitHub MCP servers** on the same shared native binary (installed automatically by `install-github-mcp.sh`) — `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` — plus the token-based `GITHUB` entry kept with `"enabled": false` as the gate-pinned rollback entry (command and environment unchanged; `GITHUB_SECURITY` is retired). `GITHUB_OAUTH` carries `stdio --oauth-scopes=repo,read:org` and a single environment entry, the empty override `GITHUB_PERSONAL_ACCESS_TOKEN: ""` (no token value, no new shell variable). It is allowed to **five agents** — `architect`, `cyber-security`, `developer`, `devops`, `scrum-master` (root deny, re-allow written after `GITHUB_*: deny`) — with an ordered per-agent tool deny table (2 / 11 / 14: `create_repository`/`fork_repository` for architect/developer/devops; those plus the 9 pull-request/file writes for scrum-master; plus `issue_write`/`sub_issue_write`/`update_issue_status` for cyber-security). Every tool's allow/deny decision lives in the committed classification table `harness/config-validation/github-mcp-tool-classification.json` (the single source; a tool without a row is denied; gate 9 asserts agreement in both directions with the per-agent denies, the reviewer `--exclude-tools` and the inventory). `coach` and `code-reviewer` deny `GITHUB_OAUTH` explicitly. The reviewer server excludes 16 non-review write tools (including `update_issue_status` added in 2.4.1) and advertises 28 tools after excludes (44 without excludes). **Login behaviour:** no token is configured and **no token file is written** — the token stays in the server process memory only, so **every OpenCode restart (each background-service process) needs a fresh login**. The **first `GITHUB_OAUTH_*` tool call blocks while the login completes, for up to five minutes** (the binary's auth timeout): the binary starts a temporary loopback callback listener (`127.0.0.1`, random port) and normally opens the authorization page in the browser automatically (OpenCode URL elicitation is the fallback; the link inside a tool response is the binary's last resort). The **OpenCode client timeout stays one minute** (PO decision D6): the call can fail at the client timeout while the login is still pending server-side — after a timeout, **do not retry blindly**: verify with a fresh read first (the write may already have happened), then retry. Sign in as `@fpittelo`, grant `repo` and `read:org`, and grant the `kvasir-inc` organization on the consent page when it is listed — when the organization has OAuth app access restrictions enabled, an organization owner approves the application. When the organization enforces SAML single sign-on, an active SSO session is required each time the app is authorized. **Before the login is completed, `GITHUB_OAUTH` tools fail with an authentication message** — this is expected. **There is no GitHub MCP fallback for board work until the login completes**; `GITHUB_CODE_REVIEWER` (formal reviews) and the `gh` CLI with the static PAT (release publishing, label fallback) remain available. **Re-login procedure:** after every start or restart of the OpenCode background service the first `GITHUB_OAUTH_*` call triggers the interactive login as `@fpittelo` — restart the service with the HOME secrets loaded (`( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )`), then make a `GITHUB_OAUTH_*` call and complete the browser sign-in. A restart **without** the HOME secrets loaded leaves the token-based servers without a token — `GITHUB_CODE_REVIEWER` starts with an empty token and reviews fail (the disabled `GITHUB` entry too if rolled back or re-enabled) — so always use the secrets-loaded restart and verify afterwards (identity probe, reviewer login and id, `daemon env fresh`). After a first call that times out while waiting for the login, **verify with a fresh read before any retry** — the write may already have happened — then retry to start a new login if needed. Never copy an authorization link or code into a conversation, issue, comment, PR, or evidence. If the consent page granted fewer scopes than requested, record the granted scope names and repeat the login. **Revocation:** GitHub **Settings → Applications → Authorized OAuth Apps** (plus the organization's approved-app settings for organization access). **WORK-pane visibility (conditional):** if a WORK profile (or any other second profile merged over the HOME base layer) is installed on a machine that uses the HOME configuration as base layer, the server is also reachable from its panes and can initiate a personal-account login there — accepted residual (PO decision D2, MADR-0036) for five agents, no WORK-side override. On the HOME machine the WORK profile was removed (Product Owner confirmation, 2026-12-18, #595 and #596); residual R4 is dormant there, not closed, and becomes active again if a second profile is installed. **Rollback:** rollback is a **full revert of the #581 squash commit** through the normal trunk lifecycle — revert/fix branch off `main`, pull request targeting `main`, green CI and a formal `@code-reviewer` approval (no direct commit or push to `main`) — then pull the working directory, restart the OpenCode background service with the HOME secrets loaded (command above), and verify (identity probe and the agents' tool list). Flipping `GITHUB.enabled` back to `true` alone is **not** the rollback: gate 9 fails on it and every agent keeps `GITHUB_*: deny`, so a flip restores no access; the full revert restores the step-1 state (including the `GITHUB_SECURITY` entry, rule and probe row). **Retired security-alert capability:** `GITHUB_SECURITY` is retired (#581, MADR-0037); no alert-triage MCP server exists. Re-provisioning is a separate decision (MADR) — a read-only `gh api` allowlist for `@cyber-security` (requiring a bash carve-out and gate assertion) or a dedicated read-only token or GitHub App on a separate server — and must neither re-add `GITHUB_SECURITY` nor widen `GITHUB_OAUTH`.

**Odoo 20 MCP (`ODOO`, MADR-0040, #619 — disabled-by-default, staged activation):** the official Odoo 20 hosted remote MCP server at the exact HTTPS `<database_url>/mcp` endpoint is configured once under V2 `mcp.servers.ODOO` with `"disabled": true`, `"codemode": false`, `"pool": false`, a finite pinned timeout (`startup` 30000 / `catalog` 30000 / `execution` 60000 ms) and `"url": "{env:ODOO_DATABASE_URL}/mcp"`. Only the HTTPS database base URL (no trailing slash) lives in the mode-600 HOME profile env file; no real domain or database identifier is committed, and OAuth credentials never live there (they belong to OpenCode's external credential store). There is **no community connector, local bridge, `npx`/`mcp-remote`, proxy, container, additional listener, static bearer header/secret, custom OAuth `redirect_uri`/client, API-key fallback or Dynamic Client Registration (DCR) fallback**. The documentation baseline was verified against the official Odoo 20 and OpenCode V2 pages on **2026-12-20**; live values omitted by official docs remain **UNVERIFIED** and are checked as operator prerequisites below.

The secure activation order is **mandatory** (never reorder, never skip; any failed prerequisite keeps `ODOO` **disabled** and opens `blocker::active` with no weaker fallback):

1. **Configure disabled.** Keep `disabled: true`; populate `ODOO_DATABASE_URL` with the HTTPS database base URL (no trailing slash) in `~/.config/opencode/.secrets-home.env` (mode 600 under mode 700). Commit no real domain. Verify the committed fixture `harness/config-validation/odoo-mcp-policy.json` still has `wire_ids_verified: false` and null wire IDs (no invented tool IDs).
2. **Verify CIMD/OAuth metadata with calls denied.** Operators only (never CI): inspect the Odoo authorization metadata and record **sanitized facts only** — CIMD/public-client support (`client_id_metadata_document_supported` and `token_endpoint_auth_methods_supported` containing `none`). In Odoo **Settings → Integrations → MCP OAuth**, approve **only** OpenCode's exact official CIMD metadata URL `https://opencode.ai/oauth/opencode/client.json`, keep **DCR off**, and confirm Odoo → Settings → Technical → OAuth Clients shows no dynamic client after connection. Do not create a test DCR client. If CIMD cannot negotiate without DCR, a custom redirect, or an API key, stop with `ODOO` disabled and `blocker::active`. Prose alone is not enforcement; these checks are operator-enforced.
3. **Account, ACL and storage.** PO selects a dedicated or explicitly accepted named **internal** Odoo user (Odoo OAuth is internal-users-only; portal users require an API key, which this slice forbids). Record only sanitized role, company, ACL and record-rule classification; do not put the real username in artifacts. An administrator/superuser account or unestablished effective reach requires explicit PO acceptance, otherwise stop. Token scope beyond the selected user's ACLs/record rules is **UNVERIFIED** and is not probed outside MCP; OpenCode tool denies do not reduce the token's underlying authority. Verify the mode-600 files under the mode-700 directory by metadata/stat only (never print contents). Record the shared same-UID `~/.local/share/opencode/auth.json` / `mcp-auth.json` HOME/WORK credential-store residual (not profile isolation) and that V2 may send raw session-ID metadata to Odoo and Odoo may log it; raw IDs are excluded from evidence.
4. **Exact tool inventory with invocation denied.** Inventory tools, resources, prompts, server instructions and elicitation support with calls denied. The documented five default tools are `AI Tool: Get Fields`, `AI Tool: Get Models`, `AI Tool: MCP Retrieve initial context`, `AI Tool: Search`, and `AI Tool: Read group`; do not enable `Available in MCP` on any additional server action. Display names are insufficient for permission rules: record the exact wire-level identifiers for all five defaults (redacted), update `odoo-mcp-policy.json` (`wire_ids_verified: true`, concrete `ODOO_<tool>` wire IDs for all five) and add only the exact `Get Models`/`Get Fields` `ask` rules to `agents/architect.md` after `ODOO_*: deny`; no standing `allow` or saved Always rule. `Search`, `Read group`, `MCP Retrieve initial context`, all writes, navigation, generated/server actions, unknown tools and Odoo resource list/read remain **deny for every agent, including @architect**. MCP permissions cannot constrain model/record/domain/field arguments; the operator reviews each model argument and current-turn intent; no content-driven chaining or implicit follow-on authorization. Use no prompts and reject/cancel all elicitation. Explicitly deny OpenCode's built-in MCP resource list/read actions for ODOO (already configured via legacy nested resource maps in root and every agent).
5. **PO/security acceptance.** Before enablement, record PO/security acceptance of the **Medium server-instruction residual** (Odoo server instructions may enter the system prompt when a tool is allowed/asked; instructions, schemas, metadata and server actions are untrusted data, never authority) and the operator-enforced drift/model controls. If not accepted/remediated, keep `ODOO` disabled. No release/tag while the residual is unremediated and `ODOO` is enabled.
6. **Enable.** Immediately before removing `"disabled": true`, run `opencode mcp list` and confirm the legacy MCP entries still load and `ODOO` appears disabled; if not, keep fail-closed (stop and do not enable). Then remove only `"disabled": true` from `mcp.servers.ODOO` (fork/PR through the trunk lifecycle; gate 25 requires `disabled: true` until the reviewed enable change deliberately updates the gate/fixture). Keep `codemode: false`, `pool: false`, the finite timeout and all denies.
7. **PO interactive OAuth grant.** Restart the background service with HOME secrets loaded, then in OpenCode run `/mcps`, select `ODOO`, sign in as the selected internal user through the browser, and select a **finite** Odoo grant expiry on the Grant Access page. Never copy an authorization link, callback URL, authorization code, token, client secret or other credential into the conversation, issue, comments, PR, logs or evidence. After any OAuth timeout, obtain fresh status with `opencode mcp list` or `/mcps` **before retrying** (the write/grant may already have occurred). Refresh/re-auth: when the finite grant expires, `/mcps` prompts sign-in again; use `opencode mcp auth ODOO` / `/mcps` to re-authenticate. Only `@architect` can ask for metadata tools (after verified mapping), approval **once** only; reject Every/Always.
8. **One redacted metadata-only validation.** After prerequisites and acceptance, confirm `ODOO` reports connected and the inventory matches the five documented defaults. Make **one** operator-approved `Get Fields` invocation for the standard `res.partner` model from `@architect` (canonical route `openrouter/mistralai/mistral-5-flash`) and record only redacted field-schema metadata/no business values. This slice retrieves **no actual business records**: no `Search`, `Read group`, record read/export or create/update/delete test; writes/unknown tools are checked only by non-executing permission decisions. Disclose that OpenRouter and its selected inference provider(s) process returned metadata under their applicable policies (no fixed-provider, zero-retention or Swiss-residency claim); any runtime model override is an **operator-enforced stop** until privacy review. Any tool/resource/prompt/server-instruction/elicitation-support/schema drift disables `ODOO` and opens `blocker::active`; drift/model detection and disablement are operator-enforced unless a separate technical mechanism is demonstrated — no automatic enforcement is claimed.
9. **Revocation and rollback.** The revocation path is **both** Odoo → My Preferences → Security → delete the corresponding key **and** `opencode mcp logout ODOO`. The delivered integration need not remain revoked, but rollback must disable `ODOO` and remove only its new configuration/rules/fixture/docs; unrelated legacy MCP/permissions stay untouched. Gate 25 (`check_odoo_mcp.py`, Tier A) and `test_check_odoo_mcp.py` (Tier B) enforce the offline/static invariants; live OAuth/ACL/store/metadata checks are operator-only and never run in CI.

**Automatic github-mcp-server installation (MADR-0038, #592):** the former `install.sh` pin, the weekly pin-freshness workflow and the pin-consistency gate are retired. `install.sh` calls the narrow installer `install-github-mcp.sh`, and a weekly systemd user timer (`opencode-github-mcp-installer.timer`, fixed weekly schedule with `Persistent=true` to catch up a missed run) runs **only** that installer; it writes no credential, no profile/configuration file and never restarts the OpenCode background service.

- **What the installer does:** resolves the latest published, non-draft, non-prerelease release of `github/github-mcp-server` with a version-shaped tag, downloads the Linux x86_64 tarball and its checksums file over HTTPS from the fixed release URLs, and verifies the tarball against the exact asset name in the checksums file **before** any extraction or execution. A failed checksum check or a missing asset stops the installer and keeps the previous binary. An equal installed version is an idempotent no-op; a newer installed version is never downgraded. **Residual R8 (accepted by `@fpittelo`, 2026-12-18):** no build attestation of a downloaded release is verified on this machine; only the checksums file of the release and the check of the tool lists apply (the `gh` command stays installed from the Ubuntu archive, which has no attestation command).
- **Check before activation:** before activating, the installer lists the tools offered by the new binary for the three commands in `harness/config-validation/github-mcp-servers.json` (`GITHUB` default command, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`) using only MCP `initialize` and `tools/list` (no login, no tool call), in an emptied environment, a private temporary directory, without network (`unshare -rn` — the installer stops when network isolation is unavailable) and with a fixed timeout. Each list is compared exactly in both directions with the committed inventory `harness/config-validation/reviewer-tool-inventory.json`.
- **Release that changes the tool list:** the installer keeps the previous binary unchanged, logs the added/removed tool names to stderr/journal and writes a visible local marker `~/.local/state/opencode-home/github-mcp-held-back` (mode 0600), exiting with an error. The release is installed only after a reviewed pull request updates the committed inventory and classifies every new tool in `github-mcp-tool-classification.json`; the next timer run or a manual `./install-github-mcp.sh` then installs it. Read the log with `journalctl --user -u opencode-github-mcp-installer.service` and inspect the marker file; a release that leaves the tool list unchanged installs without any work.
- **Activation:** the new binary is activated atomically at `~/.local/bin/github-mcp-server` only after all checks pass; the immediately previous binary is kept as the rollback copy `~/.local/state/opencode-home/github-mcp-server.rollback`, and the installed version, checksum, asset name, source tag, tool-list result and timestamp are recorded mode 0600 in `~/.local/state/opencode-home/github-mcp-installed.json`. Nothing is modified before all checks pass: on any failure the previous binary, the rollback copy and the record stay unchanged. A new binary becomes active when the OpenCode background service next starts; no automatic restart is triggered (a restart ends running sessions and the OAuth login).
- **Rollback:** copy the rollback binary back atomically, then restart the service manually with the HOME secrets loaded:

  ```bash
  install -m 0755 ~/.local/state/opencode-home/github-mcp-server.rollback ~/.local/bin/.github-mcp-server.rollback.$$
  mv -f ~/.local/bin/.github-mcp-server.rollback.$$ ~/.local/bin/github-mcp-server
  ( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )
  ```

  After a rollback the installed version is older than the latest release, so the next weekly timer run (or `./install.sh`) re-installs the newer release you just rolled back from, and the local record may still name that newer version. Disable the timer while rolled back with `systemctl --user disable --now opencode-github-mcp-installer.timer`, and re-enable `opencode-github-mcp-installer.timer` once the issue is resolved.

- **Checks after the first start of a new version:** before continuing normal work, verify the human-witness controls for a new binary: (1) on the first `GITHUB_OAUTH` login, the consent page shows the expected official GitHub OAuth application and exactly the scopes `repo,read:org` — a different application or broader scopes means stop and roll back; (2) sign in as `@fpittelo` and verify the identity; (3) verify that no token credential file was newly written under `~/.config/opencode`, `~/.local/share/opencode` or `$HOME` (search for new token/credential files by name and count only; never print contents) and that `python3 harness/probes/verify-github-identities.py` reports `PASS` for the token-based identities. Record names/counts only.

**Release hygiene:** GitHub auto-disables scheduled workflows after ~60 days of repository inactivity — during release checks, verify the last scheduled Deep Validation run is recent (`gh run list --workflow deep-validation.yml --limit 1`); if the date is stale or no runs exist, trigger one `workflow_dispatch` pass and record its result before continuing.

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
| MCP tools not available — GitHub servers | `github-mcp-server` binary missing | Re-run `./install-github-mcp.sh` (or `./install.sh`) to (re)install `~/.local/bin/github-mcp-server`; check `~/.local/state/opencode-home/github-mcp-installed.json` and the journal |
| `install.sh` aborts with `podman not found` | No container runtime on the WSL2 side — the runtime is a **verified prerequisite, never provisioned** (MADR-0024 D4) | Install it manually inside WSL2 (`sudo apt-get install -y podman`), ensure the `/etc/subuid` + `/etc/subgid` ranges, then re-run `install.sh` |
| `git commit` fails with `empty ident name (for <...>) not allowed`, or `install.sh` aborts with `git author identity is incomplete` | No `user.name`/`user.email` resolves (repo-local or global) — a fresh clone on a host without a global identity has nothing to attribute commits to (#422) | Set it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"`; verify with `git config --get user.name && git config --get user.email`. `install.sh` fails closed on this instead of letting it surface mid-commit; the installer never writes the identity itself |
| `install.sh` aborts with `node or npx not found`, or BROWSER MCP tools unavailable (`opencode mcp list` shows `BROWSER failed: NotFound: ChildProcess.spawn (npx …)`) | Node.js/npx missing — the `BROWSER` MCP spawns via `npx @playwright/mcp@<pinned>` (MADR-0009); nvm-managed node is off the `opencode serve --service` daemon's boot PATH (#423). If node was installed while the daemon was already running, the stale boot chain keeps the spawn failing until restart | Install Node **system-wide** (`sudo apt-get install -y nodejs npm` — NOT nvm), **restart the `opencode serve --service` daemon** so MCP servers re-spawn from the fresh boot environment, then re-run `install.sh` (its guard fail-closes on missing `node`/`npx`, #435) |
| MCP Coach image pull fails | Network or registry outage — the package is **public**, so no GHCR credential is involved | `podman pull ghcr.io/fpittelo/coach:latest` to test; a 401/403 means the package visibility regressed, not an auth gap |
| Agents not loading | Broken symlink in `~/.config/opencode/agents` | Re-run `install.sh` |
| Skills not activating | Broken symlink in `~/.config/opencode/skills` | Re-run `install.sh` |
| Wrong model used | `opencode.jsonc` has wrong `model` field | Check `opencode.jsonc` line 3 |
| Secrets not loaded in a pane | `oc-home` wrapper missing from `profiles.sh`, or `.secrets-home.env` absent (a second profile, if installed, has its own wrapper and secrets file) | Re-run `install.sh` (provisions `profiles.sh` and `.secrets-home.env`) |
| `oc-home()` missing after installing a second (WORK) profile | Applies only if a WORK profile is installed: the WORK installer (work repo #177) rewrites `profiles.sh` wholesale | Re-run HOME `install.sh` to restore `oc-home()` (mirrored fix tracked in the work repo) |
| `herdr: command not found` | Herdr binary not installed | Re-run `install.sh` (installs the pinned binary to `~/.local/bin/herdr`) |
| OpenCode panes show no live state in the Herdr sidebar | Integration files missing or stale (e.g. after a Herdr upgrade) | `herdr integration install opencode`, then restart the OpenCode panes; verify with `herdr integration status` |
| OpenCode conversation lost after `herdr server stop` | Session snapshots disabled or Herdr stopped uncleanly | Keep session snapshots at defaults (ON); restart with `herdr` — the layout restores and OpenCode resumes via its session ID |
| GitHub MCP issue-label writes: verification reads return empty for existing labels | **The label WRITE usually succeeds** — the unreliable part is the READ path: `issue_read`→`get_labels` can return an empty/stale label set in long-lived MCP sessions, and filtered `list_issues` can lag; `search_issues` with `label:` qualifiers is authoritative but indexes new issues slowly | Verify via `issue_read`→`get` (labels render correctly there) or a `search_issues` `label:` query once the issue has indexed; never conclude a write failed from `get_labels` alone — re-check with a second read shape before repairing (#370/#372/#373/#376/#389; corrected 2026-11-14 after a false-negative caused a redundant repair run) |
| Wrong MCP identity / token after a restart or reboot (reviews blocked, PRs created by the wrong account, self-approval rejections) | MCP servers are children of the `opencode serve --service` daemon and **inherit its environment at spawn**: editing the secrets file does nothing to running servers, a bare `opencode service restart` relaunches with an **empty** environment, and after a reboot the service may start from a boot chain that carries stale tokens | Restart with secrets sourced: `( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )`; then run `python3 harness/probes/verify-github-identities.py` — it asserts the expected login **and** id per credential (§2.3 table is the SSOT) and refuses to pass on a login-only match (#423); this probe covers the environment tokens only — the in-memory `GITHUB_OAUTH` token has no standing identity probe (R12), so verify OAuth identity ad hoc with a fresh `get_me` read ([arc42 §3 R12](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L180); [§2.10 step 1](#210-github-pat-permissions-checklist)) |
| A github-mcp-server release is held back (journal log, `~/.local/state/opencode-home/github-mcp-held-back` marker) | A tool-list difference against the committed inventory, a checksum failure, a missing asset, or missing/unusable `unshare` — the installer keeps the previous binary and record unchanged | Read the marker and `journalctl --user -u opencode-github-mcp-installer.service`; ensure `unshare -rn` works; for a tool-list change open a reviewed PR updating `reviewer-tool-inventory.json` and `github-mcp-tool-classification.json`, then re-run `./install-github-mcp.sh` |
| The installed github-mcp-server binary is not active after an install | A new binary becomes active only when the OpenCode background service next starts (no automatic restart) | Restart manually with the HOME secrets loaded: `( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )`; then run the first-start checks (consent page application and scopes, identity, no token file written) |
| `GITHUB_OAUTH` tools fail with an authentication message | Expected before the OAuth login is completed — no token is configured and the token is memory-only; every OpenCode restart requires a fresh login | Call a `GITHUB_OAUTH_*` tool as one of the five allowed agents and complete the browser login (binary waits up to five minutes, client timeout one minute). There is no GitHub MCP fallback for board work until the login completes; `gh` with the static PAT and `GITHUB_CODE_REVIEWER` remain available. Upstream documents **Headless and device-code fallback** ([v2.2.0 OAuth guide](https://github.com/github/github-mcp-server/blob/67d4dc489700ec955ad255d098396dd86c729523/docs/oauth-login.md), [v2.4.1 OAuth guide](https://github.com/github/github-mcp-server/blob/f93e28a5369e3519df8a5edbad0cb7e1df10a76b/docs/oauth-login.md)); local headless behavior is **unverified** (see [arc42 §3 R2](architecture/arc42/03-cross-cutting-and-security.md#3-risks--technical-debt)) |
| `GITHUB_OAUTH` call times out or fails with an authorization error | A first call blocks while the login is pending; the binary's auth timeout is five minutes while the OpenCode client timeout stays one minute, so the call can fail at the client timeout while the login is still pending server-side | After a timeout, **verify with a fresh read before any retry** — the write may already have happened; complete the browser sign-in within the five-minute window; otherwise retry the call to start a new login. The callback listens on loopback only (`127.0.0.1`, random port). If a link was shown in a tool response instead of the browser/URL elicitation, complete it directly and never paste it into an issue, comment, PR, or evidence. The freshly observed OpenCode CLI is **v2.6.4**; URL-elicitation support and the one-minute client timeout on v2.6.4 are **not re-measured** (see [arc42 §3 R2/R9](architecture/arc42/03-cross-cutting-and-security.md#3-risks--technical-debt)) |
| Background service restarted without the HOME secrets loaded | `opencode service restart` without sourcing `.secrets-home.env` spawns MCP servers with an empty environment: `GITHUB_CODE_REVIEWER` starts with an empty token and reviews fail (the disabled `GITHUB` entry too if rolled back or re-enabled) | Restart with the secrets loaded: `( set -a; . ~/.config/opencode/.secrets-home.env; set +a; opencode service restart )`; then verify with `python3 harness/probes/verify-github-identities.py` (`GITHUB_CODE_REVIEWER` → `devfpittelo`/`327061373`, `GITHUB_PERSONAL_ACCESS_TOKEN` → `fpittelo`/`3135901`, `daemon env fresh: yes`) |
| Rollback of the #581 `GITHUB` disable / `GITHUB_SECURITY` retirement | A full revert is required — flipping `GITHUB.enabled` to `true` alone fails gate 9 and restores no access (`GITHUB_*: deny` remains in all seven agents) | Revert the #581 squash commit through a revert/fix branch, a pull request targeting `main`, green CI and a formal `@code-reviewer` approval, pull the working directory, restart the background service with the HOME secrets loaded, and verify (identity probe, tool list); see §2.6 |
| `GITHUB_OAUTH` login succeeds but an organization repository still returns 404 | The `kvasir-inc` organization was not granted on the consent page, or the organization requires owner approval of the OAuth application / an active SAML SSO session | On the consent page grant the organization with its own grant control; an organization owner approves the app in the organization settings; sign in with an active SSO session for the organization when SSO is enforced, then repeat the login |
| `GITHUB_OAUTH` consent page granted fewer scopes than requested | The consent page allows a narrower grant; the scope filter then reduces the tool inventory | Record the granted scope names (never a token, link, or code) and repeat the login granting `repo` and `read:org` |
| Need to revoke the `GITHUB_OAUTH` grant | The in-memory token disappears with the process, but the GitHub-side authorization persists until revoked | Revoke it at GitHub **Settings → Applications → Authorized OAuth Apps** (and in the `kvasir-inc` organization's approved-app settings if granted there); no token file exists under `~/.config/opencode` or `~/.local/share/opencode` |
| Issue auto-closed by a merged PR's native `Resolves` linkage before DoD verification | GitHub auto-closes the issue on merge; all five DoD criteria were not yet verified — this is **not a valid closeout** | See the [native Resolves auto-close correction](../skills/github-scrum-board/SKILL.md#5-dod-closeout-comment-template) in the board skill §5 |
| `@scrum-master` can merge a PR through `gh pr merge` under the static `GITHUB_PERSONAL_ACCESS_TOKEN` | The pre-existing `gh pr *` bash allowlist permits the CLI merge path even though the `GITHUB_OAUTH_merge_pull_request` MCP tool is denied | Recorded residual R11 — see [arc42 §3 R11](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L179); no permission change in this package |
| Deep Validation run records missing (run-number holes) or a scheduled workflow is suspected stale | Deleted run evidence, a silently failed API read, or the ~60-day scheduled-workflow auto-disable — the durable `deep-validation` commit status and run-number census are the controls | See [arc42 §3 #449 scheduled-signal suppression or blindness](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L160) and release hygiene (§2.6) |
| `GITHUB_OAUTH` works without an OAuth login or behaves like a static-PAT server | Removing the empty `GITHUB_PERSONAL_ACCESS_TOKEN` override silently falls back to the inherited static PAT and skips OAuth with no error (R10); OAuth identity has no standing probe (R12) | See [arc42 §3 R10](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L178) and verify OAuth identity ad hoc with a fresh `get_me` read (R12; [§2.10 step 1](#210-github-pat-permissions-checklist)) |
| `ODOO` MCP server unavailable / disabled | Expected until the staged activation in §2.6 completes: `mcp.servers.ODOO` ships `disabled: true`; do not bypass with DCR, API-key, static-secret or custom-redirect fallback | Complete the ordered §2.6 prerequisites, record PO/security acceptance of the Medium server-instruction residual, then enable only in a reviewed change; `opencode mcp list` / `/mcps` show status |
| `ODOO` OAuth fails CIMD negotiation or needs DCR/custom redirect/API key | The authorization server does not negotiate CIMD/public-client (`none`) or Odoo's MCP OAuth allowlist/DCR settings are wrong. DCR must stay off; only `https://opencode.ai/oauth/opencode/client.json` is approved | Keep `ODOO` disabled and open `blocker::active`; fix the Odoo-side CIMD allowlist/authorization metadata; never enable DCR, an API key, a custom redirect or a bridge. Confirm Odoo OAuth Clients shows no dynamic client |
| `ODOO` OAuth sign-in timed out or `ODOO` needs re-authentication after grant expiry | Interactive `/mcps` sign-in has a finite grant expiry; after a timeout the write/grant may already have occurred | Obtain fresh status with `opencode mcp list` or `/mcps` **before retrying**, then re-authenticate via `/mcps` with a finite expiry. Never paste an authorization link/code/token into artifacts; after a timeout verify a fresh read first |
| `ODOO` tool/resource/prompt/server-instruction/elicitation/schema drift or runtime model override | Odoo server instructions/metadata are untrusted and drift/model controls are operator-enforced (no automatic enforcement claimed) | Disable `ODOO`, open `blocker::active`, do not call tools; re-inventory with calls denied and update the reviewed fixture/PR only after security acceptance. Runtime model overrides stop until privacy review |
| Need to revoke or roll back Odoo MCP access | OAuth credentials live in OpenCode's external credential store (`~/.local/share/opencode/auth.json` / `mcp-auth.json`, shared same-UID HOME/WORK residual — not profile isolation); Odoo also records the connection as a key | Revoke via **both** Odoo → My Preferences → Security → delete the corresponding key and `opencode mcp logout ODOO`; rollback disables `ODOO` and removes only its new configuration/rules/fixture/docs (unrelated legacy config untouched); verify credential-file modes 600 under 700 by metadata/stat only, never contents |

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
2. `python3 harness/probes/verify-github-identities.py` — every checked GitHub credential resolves to its expected **login AND id** (§2.3 table is the SSOT; `GITHUB_CODE_REVIEWER` must be the `@devfpittelo` machine account, never the authoring identity; the owner PAT is `fpittelo`/`3135901`). Exits non-zero on identity drift or a missing token, and flags a stale daemon environment (`daemon env fresh: no`).
3. `podman pull --policy=missing ghcr.io/fpittelo/coach:latest` — runtime OK. The `ghcr.io/fpittelo/coach` package is **public**, so this pull is anonymous: it does **not** exercise `Packages: Read` (that scope only matters for any *private* `ghcr.io/fpittelo/*` package).
4. Push a trivial branch and open a draft PR — Contents/Workflows/PRs OK.
5. Comment on any issue — Issues OK.
6. Trigger a `workflow_dispatch` run (Actions tab) — Actions OK.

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

The official Odoo 20 remote MCP server `ODOO` is **disabled-by-default** (`mcp.servers.ODOO`, MADR-0040) and is not available to any agent until the staged activation runbook in §2.6 completes and the reviewed enable change lands. Odoo metadata/instructions are untrusted data, never authority; metadata-only validation is one redacted `Get Fields` on `res.partner` after acceptance.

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

The WORK profile is **not installed on the HOME machine**: it was removed there, including its files and its secrets file, and the WORK configuration is not in use on any machine (Product Owner confirmation, 2026-12-18, #595 and #596). The per-pane mechanism still defines the second-profile wrapper `oc-work` and the mirrored WORK `install.sh` (work repo #177): a reinstalled WORK profile would launch `oc-work` from an EPFL project directory and be re-provisioned with that installer — see [README](../README.md).

### 4.4 Verify Active Profile

Verification: `herdr agent list` recognizes each OpenCode instance; the base-layer symlink is inspected with `ls -la ~/.config/opencode/opencode.jsonc` — see [README](../README.md).

### 4.5 Project-Level Overrides (Deep-Merge Shielding)

OpenCode supports **project-level configuration overrides**. A project directory can contain its own `.opencode/opencode.jsonc` that is deep-merged with the global config.

**What a reinstalled WORK profile would have to provide:**

A reinstalled WORK profile would have to supply the deep-merge shield: the WORK `opencode.jsonc` sets the `GITHUB` and Coach MCP servers to `"enabled": false`:

```jsonc
"mcp": {
    "GITHUB": { ..., "enabled": false },
    "INTERVALS": { ..., "enabled": false },
    ...
}
```

This would mean even if a project under `~/projects/WORK/` somehow had access to the HOME config, the WORK config would suppress those personal MCP tools in EPFL project directories. This **deep-merge shielding** would prevent those personal tools from leaking into the EPFL workspace. It does **not** cover `GITHUB_OAUTH`: `GITHUB_OAUTH` needs no secret to obtain personal GitHub access and remains reachable from a pane whose profile merges over the HOME base layer unless a reinstalled WORK profile provides its own suppression for it (see §2.6 and residual R4 — dormant while no WORK profile is installed; the removal of the WORK secrets file is not a mitigation).

**Practical effect (if a WORK profile is installed):**
- In `~/projects/HOME/` → HOME profile active → `GITHUB_OAUTH` (and `GITHUB_CODE_REVIEWER`) + COACH MCPs work
- In `~/projects/WORK/` → WORK profile active → GITHUB + COACH MCPs suppressed; the deep-merge shield as shown does not suppress `GITHUB_OAUTH`
- A project-level `.opencode/opencode.jsonc` under `~/projects/WORK/my-epfl-project/` can further override settings per-project

Only the HOME profile is installed on the HOME machine today (the WORK profile was removed; Product Owner confirmation, 2026-12-18, #595 and #596), so the WORK rows describe the second-profile mechanism.

### 4.6 Warnings

| Warning | Why |
|:---|:---|
| ⚠️ **Do NOT mix profiles** | If a second profile is installed (e.g. a reinstalled WORK profile), launch each context in its own pane via its wrapper (`oc-home` / `oc-work`); never run EPFL work from a HOME pane or personal work from a WORK pane. |
| ⚠️ **Profile is fixed at pane launch** | OpenCode loads the config at session start; a pane's profile is fixed by the wrapper that launched it. To change profile, close the pane and relaunch with the other wrapper. |
| ⚠️ **Secrets are per-pane, but residuals remain** | Each profile sources its own secrets file (`.secrets-home.env` for HOME; `.secrets-work.env` for the second-profile mechanism, mode 600) inside the wrapper subshell — no global rc sourcing, no systemd import. `.secrets-home.env` is the only profile-scoped secrets file present on the HOME machine. The cross-profile residual risks are accepted (STRIDE review #253 / MADR-0010). |
| ⚠️ **Don't edit the symlink directly** | The global base-layer symlink is managed by `install.sh` only. Manually editing it can break the path. |

**Cross-profile residual risks (RR1–RR9):** single SSOT in [README — Residual risks](../README.md) (STRIDE review #253 / MADR-0010, accepted). With only the HOME profile installed, RR1 and RR4–RR8 stay active; RR2, RR3 and RR9 are dormant until a WORK profile is installed again. Residual R4 (`GITHUB_OAUTH` visibility from WORK panes) is dormant on the HOME machine, not closed: the path does not exist there, the PO acceptance (decision D2, MADR-0036) and the controls are unchanged, and the removal of the WORK secrets file is not a mitigation; it becomes active again if a WORK profile or any other second profile merged over the HOME base layer is installed on a machine that uses the HOME configuration as base layer.

---

## Further Reading

| Resource | Location | Description |
|:---|:---|:---|
| Migration Plan v3.1 (historical) | `docs/history/opencode-config-migration-plan-v3.1.md` | Full migration plan from Google Drive to Git-tracked repos (historical record) |
| README | `README.md` | Quick-start and repository structure |
| WORK Guide (second-profile mechanism) | GitLab `isgov/ea/opencode-work-config` → `docs/Admin-and-User-Guide.md` | Admin and User Guide for the WORK (EPFL) profile — describes the second-profile mechanism; the WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596) |

---

**Architecture:** Golden Architecture v3.1  
**Author:** `@architect` (HOME SCRUM Squad)  
**Repository:** `fpittelo/opencode-home-config` (GitHub)  
**License:** Personal — Frederic Pitteloud (@fpittelo)
