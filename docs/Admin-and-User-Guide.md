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
4. [Launching OpenCode (standard launch)](#4-launching-opencode-standard-launch)
   - [How Standard Launch Works](#41-how-standard-launch-works)
   - [Start a Standard Session](#42-start-a-standard-session)
   - [Service Restart with Secrets](#43-service-restart-with-secrets)
   - [Verify Launch and Secrets](#44-verify-launch-and-secrets)
   - [Project-Level Overrides (Deep-Merge Shielding)](#45-project-level-overrides-deep-merge-shielding)
   - [Warnings](#46-warnings)

---

## 1. What is OpenCode?

OpenCode is an AI-powered coding assistant that runs on your workstation. It uses **agents** (specialized AI personas like an architect, developer, or coach), **skills** (domain-specific knowledge modules), and **MCP tools** (external service connectors like GitHub and Intervals.icu) to help you work on projects. OpenCode reads a configuration file (`opencode.jsonc`) that defines which AI models to use, which agents and skills are available, and which external tools are connected.

You run OpenCode by navigating to a project directory and launching the standard `opencode` command from an interactive shell (see §4). Secrets live in `~/.config/opencode/.secrets.env` and are sourced by `~/.bashrc` and `~/.profile`. The HOME/WORK profile separation mechanism is retired ([MADR-0042](adr/0042-return-to-standard-opencode-launch-and-retire-profile-separation.md)); the WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596), including its files and its secrets file — the WORK configuration is not in use on any machine. Non-interactive shells do not inherit the secrets: source the file first or use the explicit sourced service-restart command. The agents then help you plan, code, review, and manage your work — all from your terminal.

---

## 2. Admin Guide

This section is for the person who sets up and maintains the OpenCode environment on a workstation (e.g., VIDAR).

### 2.1 Prerequisites

| Requirement | Details |
|:---|:---|
| **OS** | Linux (tested on Ubuntu/Debian) |
| **Shell** | `bash` (for `~/.bashrc` + `~/.profile` sourcing) |
| **Podman** | Rootless, on the **WSL2 side** — **harness-only** runtime for the `harness/run.sh` container fallback. `install.sh` verifies it fail-closed (**presence only**: a `command -v podman` check; it does not assert rootless mode or the subuid ranges) and never provisions ([MADR-0024](adr/0024-adopt-podman-as-the-local-container-runtime-for-mcp-servers.md) D4). It is no longer used by the `INTERVALS` MCP server, which is the official remote Intervals.icu MCP Connector with OAuth ([MADR-0043](adr/0043-transition-the-intervals-mcp-server-to-the-official-intervals-icu-mcp-connector-with-cimd-oauth.md), #635); `install.sh` no longer pre-pulls a Coach image. Requires `/etc/subuid` + `/etc/subgid` ranges for your user (`usermod --add-subuids 100000-165535 --add-subgids 100000-165535 <user>`) — without them rootless startup fails |
| **OpenCode CLI** | Installed at `~/.opencode/bin/opencode` (v1.18.29+) |
| **Git** | Installed and configured with SSH keys for GitHub. `install.sh` verifies fail-closed (**presence only**) that `user.name` and `user.email` resolve — repo-local or global, whatever git would use for a commit here — and never sets an identity itself (#422). A fresh clone without one fails every commit with `empty ident name (for <...>) not allowed`, so configure it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"` |
| **openssl** | Installed (required by `install.sh` to verify the pinned `@playwright/mcp` tarball integrity, #207) |
| **github-mcp-server installer prerequisites** | `curl`, `tar`, `sha256sum`, `python3`, `flock`, `unshare` (user namespaces for the isolated pre-activation tool-list check — fail-closed when unavailable). The installer is fail-closed on a missing command; it does not use `gh`. |
| **Node.js + npx** | On the **WSL2 side**, **system-wide** (`sudo apt-get install -y nodejs npm`) — **not** nvm: the `opencode serve --service` daemon spawns MCP servers from its boot-environment PATH, and an nvm-managed node lives off that PATH (the #423 boot-chain failure mode). Required by the `BROWSER` MCP server, which runs via `npx @playwright/mcp@<pinned>` (MADR-0009); `install.sh` fail-closes on a missing `node`/`npx` (#435). No version pin — distro-managed OS toolchain (the pin philosophy applies to our artifacts, not the OS toolchain) |
| **GitHub account** | With access to `fpittelo/opencode-home-config` |

### 2.2 Installation

Deploy (clone + install) commands: SSOT is [README — Installation](../README.md). Linux/WSL only — native Windows and Git Bash are unsupported (use WSL2 with the clone inside the WSL filesystem, never under `/mnt/c`).

**Freshen (Linux/WSL):** pull the latest `main` and re-run the idempotent installer in one fail-closed command:

```bash
cd ~/projects/opencode-home-config && ./freshen.sh
```

**Windows via WSL2:** from PowerShell, `wsl -- bash -lc 'cd ~/projects/opencode-home-config && ./freshen.sh'` (deploy one-liner and rationale: [README — Deploy & freshen](../README.md#deploy--freshen)).

**What `install.sh` does:**

| Step | Action | Target |
|:---|:---|:---|
| 1 | Symlink the config file | `~/.config/opencode/opencode.jsonc` → repo's `opencode.jsonc` |
| 1 | Symlink the agents directory | `~/.config/opencode/agents` → repo's `agents/` |
| 1 | Symlink the skills directory | `~/.config/opencode/skills` → repo's `skills/` |
| 2 | Run the narrow `install-github-mcp.sh` installer — resolves the latest non-draft, non-prerelease release of `github/github-mcp-server`, verifies the tarball against the release checksums file, checks the tool lists of the three configured server commands against the committed inventory in an isolated sandbox, then activates atomically with a rollback copy and a 0600 local record (no version pin; idempotent equal-version no-op, never downgrades) | `~/.local/bin/github-mcp-server` |
| 3 | Install pinned `herdr` v0.9.5 binary — downloaded from the official Herdr release, SHA256-verified against the pinned release-asset digest (skipped if the pinned version is already installed) | `~/.local/bin/herdr` |
| 4 | Verify the pinned `@playwright/mcp` v0.0.83 registry tarball (SHA512 via `openssl`; read-only pin-time audit — nothing is installed, `npx` resolves the pinned version at session start) | npm registry (verification only) |
| 5 | Verify the harness container runtime (`podman`, fail-closed presence guard only — no image is pulled; `INTERVALS` is the official remote connector since #635/MADR-0043) | `podman` on `PATH` (harness `run.sh` fallback) |
| 6 | Remove the retired profile wrapper snippet and create or migrate the standard secrets file (mode 600, umask 077, `export VAR=` entries; an older profile-scoped secrets file is migrated per the merge matrix and removed; values are never printed) | `~/.config/opencode/.secrets.env` |
| 7 | Shell integration and legacy cleanup: remove retired source lines from `~/.bashrc` / `~/.profile` (anchored to source lines), add the canonical `.secrets.env` source line to both idempotently, unset the systemd user environment (verified secret-free), remove the legacy `/AI_OS_ROOT` switcher | `~/.bashrc`, `~/.profile`, systemd user session |
| 8 | Install the narrow weekly systemd user timer (`opencode-github-mcp-installer.timer` + `.service`) that runs ONLY `install-github-mcp.sh` on a fixed weekly schedule and catches up a missed run (`Persistent=true`); no credential, no profile/config write, no OpenCode background-service restart | `~/.config/systemd/user/` |

The installer is **idempotent** — running it again will update the symlinks and converge each rc file to exactly one canonical source line, but will NOT overwrite existing `.secrets.env` values.

### 2.3 Secrets Management

Secrets mechanics (standard `.secrets.env` path, `export VAR=` format, interactive-shell sourcing, sourced service restart, widened-exposure residual): SSOT is [README — Standard launch and secrets](../README.md) and arc42 [Security & Privacy §1.1](architecture/arc42/03-cross-cutting-and-security.md) / [Configuration & Secrets §1.3](architecture/arc42/03-cross-cutting-and-security.md#13-configuration--secrets).

**Format requirement:** entries in `~/.config/opencode/.secrets.env` must use the `export VAR=` form; a non-`export` assignment would not be exported to child processes under a plain rc `source` (fail-safe direction: the variable stays missing rather than leaking).

**Required environment variables (HOME profile):**

| Variable | Purpose | Where to get it |
|:---|:---|:---|
| `OPENROUTER_HOME_API_KEY` | OpenRouter API access (OpenRouter models) | https://openrouter.ai/keys |
| `EPFL_AI_API_KEY` | Optional EPFL AI provider access (four explicitly selectable models, MADR-0034) | https://portal.rcp.epfl.ch/aiaas/keys (EPFL network/VPN; dedicated personal non-admin key with quota) |
| `GITHUB_PERSONAL_ACCESS_TOKEN` | Owner PAT — `gh` CLI release publishing and label fallback, and the disabled `GITHUB` rollback entry (`GITHUB_OAUTH` uses interactive OAuth with no token) | https://github.com/settings/tokens (fine-grained, read/write) |
| `GITHUB_TOKEN_CODE_REVIEWER` | GitHub MCP server `GITHUB_CODE_REVIEWER` for @code-reviewer (the @devfpittelo machine account — PR approvals under separation of duties) | https://github.com/settings/tokens (fine-grained, read/write) |

The **four-variable** template is created by `install.sh`. The retired Intervals.icu API-key and athlete-ID variables are scrubbed from existing `.secrets.env` files line-wise (MADR-0043, #635) — the `INTERVALS` MCP server is the official Intervals.icu MCP Connector with OAuth and no API key. Those retired names remain in the systemd `unset-environment` + verify list.

**Service-daemon semantics (#423):** provider runtimes and MCP servers are owned by the `opencode serve --service` daemon and **inherit its environment at spawn** — editing the secrets file does nothing to running servers (no error), and a bare `opencode service restart` relaunches the daemon with an **empty** environment (breaking every token). After editing secrets — or after a host reboot, where the boot chain may carry stale values — restart with the secrets sourced:

```bash
( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )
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
nano ~/.config/opencode/.secrets.env

# Fill in your keys (replace the <...> placeholders):
# export OPENROUTER_HOME_API_KEY="<your-openrouter-key>"
# export EPFL_AI_API_KEY="<your-dedicated-epfl-ai-key>"
# export GITHUB_PERSONAL_ACCESS_TOKEN="<your-github-token>"
# export GITHUB_TOKEN_CODE_REVIEWER="<your-code-reviewer-token>"

# Verify permissions
ls -la ~/.config/opencode/.secrets.env
# Should show: -rw------- ... .secrets.env

# Interactive shells source .secrets.env via ~/.bashrc and ~/.profile and
# launch the standard command:
opencode

# In a non-interactive shell, source the file first (set -a exports):
# ( set -a; . ~/.config/opencode/.secrets.env; set +a )

# Verify all 4 keys are populated in the shell (without printing values)
for v in OPENROUTER_HOME_API_KEY EPFL_AI_API_KEY GITHUB_PERSONAL_ACCESS_TOKEN GITHUB_TOKEN_CODE_REVIEWER; do
    echo "$v: $([ -n "${!v}" ] && echo 'OK' || echo 'EMPTY')"
done
```

> **Security:** Never print secret values. Never commit `.secrets.env`. The `.gitignore` already excludes it. Gitleaks scans every push in CI.

**Optional EPFL AI provider (MADR-0034):** `epfl-ai` exposes exactly `moonshotai/Kimi-K3.1-Pro`, `zai-org/GLM-5.3`, `zai-org/GLM-5.3-Flash`, and `deepseek-ai/DeepSeek-V4.1-Flash-1017` for deliberate selection with `/models`. No EPFL model is a default or agent assignment. EPFL RCP is an on-prem shared multi-tenant OpenAI-compatible service. Under the PO's explicit 2026-12-14 risk acceptance, any HOME content included in a request may be sent to EPFL infrastructure; WORK/professional content remains out of scope. This is not DLP or content inspection.

Use a dedicated personal non-admin key with a quota and, if the private RCP portal supports it, a server-side allowlist for exactly those four model IDs. The OpenCode roster alone is not a server-side authorization boundary. If the variable is unset or empty, model discovery and the OpenRouter defaults remain healthy, but explicitly selecting EPFL may attempt and retry an unauthenticated request before failing; no credential is sent and no other provider is used as a fallback. Provision the key and restart the service with HOME secrets sourced before using EPFL models.

### 2.4 Directory Structure

SSOT: [README — Recommended Directory Structure on VIDAR](../README.md).

### 2.5 Trunk+Tag Git Lifecycle

SSOT: the `home-governance` skill §5 ([SKILL.md](../skills/home-governance/SKILL.md), MADR-0017) — single trunk `main`, feature-branch isolation, squash merge, tag-from-trunk releases under explicit PO approval; summarized in [README — Governance](../README.md).

### 2.6 MCP Servers

SSOT: arc42 [Context & Building Blocks §5](architecture/arc42/01-context-and-building-blocks.md) — C4 container view, building-block table, and the namespace-exclusivity invariants; runtime registry: [opencode.jsonc](../opencode.jsonc).

**Harness container runtime (MADR-0024, #635/MADR-0043):** Podman is now **harness-only** — it backs the `harness/run.sh` container fallback (rootless, daemonless — no root-equivalent socket). `install.sh` verifies that `podman` is on `PATH` (fail-closed, **presence only**) and never installs it; it no longer pre-pulls any Coach image. The `GITHUB*` servers stay on the shared auto-installed native binary (MADR-0038), `INTERVALS` is the official remote Intervals.icu MCP Connector (below), and `BROWSER` on pinned `npx` — no MCP server uses a container. **Browser channel (#435):** `BROWSER` launches with `--browser chromium` — the Playwright-managed Chromium build ("Chrome for Testing") under `~/.cache/ms-playwright` (self-contained: no host Chrome dependency, no root install at runtime; the host `chrome` channel fails on VIDAR). That build is version-coupled to the MCP package's bundled Playwright driver (TOCTOU residual, MADR-0009 analog): if a future package bump demands a newer browser build, refresh it with the package's own CLI — `npx @playwright/mcp install-browser` (pin the package version exactly as in `opencode.jsonc`). Do **not** use bare `npx playwright install chromium`: it resolves the latest standalone Playwright and can download a browser revision the MCP driver does not expect (observed #435). First-time provisioning on a fresh host may additionally need system libraries once, via the same CLI with root: `sudo npx @playwright/mcp install-browser --with-deps`.

**GitHub MCP topology (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`; disabled `GITHUB` rollback entry — MADR-0035 #573, MADR-0036 #576, MADR-0037 #581, MADR-0038 #592):** `opencode.jsonc` declares **two enabled GitHub MCP servers** on the same shared native binary (installed automatically by `install-github-mcp.sh`) — `GITHUB_OAUTH` and `GITHUB_CODE_REVIEWER` — plus the token-based `GITHUB` entry kept with `"enabled": false` as the gate-pinned rollback entry (command and environment unchanged; `GITHUB_SECURITY` is retired). `GITHUB_OAUTH` carries `stdio --oauth-scopes=repo,read:org` and a single environment entry, the empty override `GITHUB_PERSONAL_ACCESS_TOKEN: ""` (no token value, no new shell variable). It is allowed to **five agents** — `architect`, `cyber-security`, `developer`, `devops`, `scrum-master` (root deny, re-allow written after `GITHUB_*: deny`) — with an ordered per-agent tool deny table (4 / 13 / 16: `create_repository`/`fork_repository` plus the two formal-review tools `add_comment_to_pending_review`/`pull_request_review_write` — denied for all five OAuth agents per MADR-0039, preserving formal GitHub reviews exclusively with `@devfpittelo` via `GITHUB_CODE_REVIEWER` — for architect/developer/devops; those plus the 9 pull-request/file writes for scrum-master; plus `issue_write`/`sub_issue_write`/`update_issue_status` for cyber-security). Every tool's allow/deny decision lives in the committed classification table `harness/config-validation/github-mcp-tool-classification.json` (the single source; a tool without a row is denied; gate 9 asserts agreement in both directions with the per-agent denies, the reviewer `--exclude-tools` and the inventory). `coach` and `code-reviewer` deny `GITHUB_OAUTH` explicitly. The reviewer server excludes 16 non-review write tools (including `update_issue_status`, added in 2.4.1) and advertises 29 tools after excludes (45 without excludes; `get_file_blame` added read-only in 2.4.2). **Login behaviour:** no token is configured and **no token file is written** — the token stays in the server process memory only, so **every OpenCode restart (each background-service process) needs a fresh login**. The **first `GITHUB_OAUTH_*` tool call blocks while the login completes, for up to five minutes** (the binary's auth timeout): the binary starts a temporary loopback callback listener (`127.0.0.1`, random port) and normally opens the authorization page in the browser automatically (OpenCode URL elicitation is the fallback; the link inside a tool response is the binary's last resort). The **OpenCode client timeout stays one minute** (PO decision D6): the call can fail at the client timeout while the login is still pending server-side — after a timeout, **do not retry blindly**: verify with a fresh read first (the write may already have happened), then retry. Sign in as `@fpittelo`, grant `repo` and `read:org`, and grant the `kvasir-inc` organization on the consent page when it is listed — when the organization has OAuth app access restrictions enabled, an organization owner approves the application. When the organization enforces SAML single sign-on, an active SSO session is required each time the app is authorized. **Before the login is completed, `GITHUB_OAUTH` tools fail with an authentication message** — this is expected. **There is no GitHub MCP fallback for board work until the login completes**; `GITHUB_CODE_REVIEWER` (formal reviews) and the `gh` CLI with the static PAT (release publishing, label fallback) remain available. **Re-login procedure:** after every start or restart of the OpenCode background service the first `GITHUB_OAUTH_*` call triggers the interactive login as `@fpittelo` — restart the service with the HOME secrets loaded (`( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`), then make a `GITHUB_OAUTH_*` call and complete the browser sign-in. A restart **without** the HOME secrets loaded leaves the token-based servers without a token — `GITHUB_CODE_REVIEWER` starts with an empty token and reviews fail (the disabled `GITHUB` entry too if rolled back or re-enabled) — so always use the secrets-loaded restart and verify afterwards (identity probe, reviewer login and id, `daemon env fresh`). After a first call that times out while waiting for the login, **verify with a fresh read before any retry** — the write may already have happened — then retry to start a new login if needed. Never copy an authorization link or code into a conversation, issue, comment, PR, or evidence. If the consent page granted fewer scopes than requested, record the granted scope names and repeat the login. **Revocation:** GitHub **Settings → Applications → Authorized OAuth Apps** (plus the organization's approved-app settings for organization access). **WORK-pane visibility (conditional):** if a WORK profile (or any other second profile merged over the HOME base layer) is installed on a machine that uses the HOME configuration as base layer, the server is also reachable from its panes and can initiate a personal-account login there — accepted residual (PO decision D2, MADR-0036) for five agents, no WORK-side override. On the HOME machine the WORK profile was removed (Product Owner confirmation, 2026-12-18, #595 and #596); residual R4 is dormant there, not closed, and becomes active again if a second profile is installed. **Rollback:** rollback is a **full revert of the #581 squash commit** through the normal trunk lifecycle — revert/fix branch off `main`, pull request targeting `main`, green CI and a formal `@code-reviewer` approval (no direct commit or push to `main`) — then pull the working directory, restart the OpenCode background service with the HOME secrets loaded (command above), and verify (identity probe and the agents' tool list). Rollback of the MADR-0039 formal-review denies is atomic with its decision record: revert the implementation squash commit and then the decision-record squash commit #610 / `e24a9f7` in reverse merge order; an implementation-only revert is not valid while MADR-0039 remains `accepted`. Flipping `GITHUB.enabled` back to `true` alone is **not** the rollback: gate 9 fails on it and every agent keeps `GITHUB_*: deny`, so a flip restores no access; the full revert restores the step-1 state (including the `GITHUB_SECURITY` entry, rule and probe row). **Retired security-alert capability:** `GITHUB_SECURITY` is retired (#581, MADR-0037); no alert-triage MCP server exists. Re-provisioning is a separate decision (MADR) — a read-only `gh api` allowlist for `@cyber-security` (requiring a bash carve-out and gate assertion) or a dedicated read-only token or GitHub App on a separate server — and must neither re-add `GITHUB_SECURITY` nor widen `GITHUB_OAUTH`.

**Hostinger API MCP (`HOSTINGER`, MADR-0041, #623):** the official Hostinger API MCP server is configured as a single enabled V2 hosted remote entry `mcp.servers.HOSTINGER` — `"type": "remote"`, `"url": "https://mcp.hostinger.com"`, `"codemode": false`, `"pool": false` and a finite pinned timeout (`startup` 30000 ms, `catalog` 30000 ms, `execution` 60000 ms). OAuth 2.1 runs at OpenCode V2 defaults — no `oauth` block, no `headers`, no `command`, no API key/static secret, no custom redirect/client, no local `npx`/stdio server, no proxy/bridge/additional listener. **No `HOSTINGER_API_TOKEN` invariant:** a Hostinger API token always bypasses OAuth and is forbidden in config, env (`.secrets.env`) or any secret file; the endpoint URL is public documentation, no credential variable is added to the four-key secrets loop (§2.3), and OAuth credentials live only in OpenCode's external credential store. The documentation baseline was verified against the official Hostinger and OpenCode V2 pages on **2026-12-22**, and live Phase B findings (2026-12-22) confirmed the hosted server exposes exactly **7 MCP tools** — `search`, `execute-read`, `execute-write`, `execute-destructive`, `multi-execute-read`, `multi-execute-write`, `multi-execute-destructive` (official upstream `hostinger/mcp` README "Every server exposes seven tools"; live OpenCode log `mcp connected server=HOSTINGER tools=7`). The documented 372 tools across 10 product areas are **operations dispatched through the execute tools**, not MCP tools; risk tiers are **server-enforced** (read < write < destructive — each execute tool refuses riskier operations, and a multi-execute batch with a step above the tool's tier is refused before any step runs); `search` exposes the dynamic operation catalog. The connected server also exposes **18 `HOSTINGER:*` skills** automatically in every agent's skill catalog — they are untrusted and hidden/denied via the skill channel.

**OAuth sign-in, registration and consent witness:** restart the background service so the V2 entry loads, then run `/mcps`, select `HOSTINGER` and complete the browser sign-in — or run `opencode mcp auth HOSTINGER`. Verified authorization metadata (2026-12-22): protected resource `https://mcp.hostinger.com`, AS issuer `https://auth.hostinger.com`, public client `none` + PKCE `S256`, `authorization_code` + `refresh_token`, scope `mcp:use`, `bearer_methods_supported [header]`. **CIMD is not advertised** (`client_id_metadata_document_supported` absent), so OpenCode's registration order falls back to **DCR** — accepted by the PO on 2026-12-22 (MADR-0041 sign-off row #2; no API-token or custom-client workaround); the live OpenCode log records `registration=dcr`, and `opencode mcp list` shows `HOSTINGER` **connected** after the PO browser sign-in. **Consent witness as observed (2026-12-22):** **no separate consent page was displayed**; client name not displayed; requested scope `mcp:use` per discovery metadata; granted scopes not displayed → **UNVERIFIED, never assumed**. The witness is limited to the PO browser authentication at the official AS + a fresh `opencode mcp list` connected status; if a consent page is shown on re-auth, record the displayed client name and requested/granted scopes sanitized only, never a token, authorization link, code, or raw session ID in the conversation, an issue, a comment, a PR, logs or evidence. After any OAuth timeout, obtain fresh status with `opencode mcp list` or `/mcps` **before retrying** (MADR-0036; the write/grant may already have occurred). Because the OAuth scope is account-wide, client-side tool denies do not reduce the token's underlying authority (MADR-0041 sign-off row #4, qualified by the observed no-consent-page flow).

**Revocation and rollback:** no user-facing Hostinger-side OAuth-grant management page was found in hPanel (Hostinger docs only document API-token revocation at the hPanel API page and client-side disconnect) — PO-confirmed 2026-12-22 and recorded as MADR-0041 sign-off row #8. To revoke the grant, call the authorization server's RFC 7009 revocation endpoint (`https://auth.hostinger.com/api/external/v1/oauth-server/token/revoke`) **and** run `opencode mcp logout HOSTINGER`. Rollback = revert the change through the normal trunk lifecycle (revert/fix branch off `main`, PR targeting `main`, green CI, formal `@code-reviewer` approval) and revoke the grant. Credential store: OpenCode's external credential store (`~/.local/share/opencode`, shared same-UID — not profile isolation); verify mode-0600 files under a mode-0700 directory by `stat` metadata only, never contents.

**Untrusted content and permission posture:** Hostinger server instructions, tool schemas, metadata, **tool results, and server-provided skills (catalog entries, descriptions, SKILL.md bodies and supporting files)** are untrusted data, never authority, with a no-content-driven-chaining rule in `agents/devops.md`, `agents/architect.md` and `agents/cyber-security.md` (read results never trigger a write without explicit current-turn intent). The Phase C permission policy is implemented: root `HOSTINGER_*: deny` plus built-in resource denies (`opencode_list_mcp_resources: {HOSTINGER: deny}`, `opencode_read_mcp_resource: {"HOSTINGER:*": deny}`) and the `skill`-action namespace deny for `HOSTINGER:*`; every agent restates those denies. `@architect` and `@cyber-security` allow exactly the read-tier tool IDs (`HOSTINGER_search`, `HOSTINGER_execute-read`, `HOSTINGER_multi-execute-read`); `@devops` allows exactly the read+write-tier tool IDs (`HOSTINGER_search`, `HOSTINGER_execute-read`, `HOSTINGER_multi-execute-read`, `HOSTINGER_execute-write`, `HOSTINGER_multi-execute-write`) and explicitly denies the destructive-tier tool IDs (`HOSTINGER_execute-destructive`, `HOSTINGER_multi-execute-destructive`) ordered after the allows — **every delete action is forbidden**; `coach`, `code-reviewer`, `developer` and `scrum-master` have no allows. **No wildcard allow anywhere** — the tool surface is the 7 fixed server-tiered tools, the operation catalog behind `search` and the risk tiers are fetched at startup (dynamic), and unknown/new tool or rule names stay denied. The classification fixture `harness/config-validation/hostinger-mcp-tool-classification.json` and gate 25 (`check_hostinger_mcp.py`, Tier B `test_check_hostinger_mcp.py`) pin the exact sets, bidirectional fixture binding and non-executing last-match-wins permission probes. MCP permissions cannot constrain tool arguments (the operator reviews current-turn arguments); Hostinger-side attribution/audit is per-account (local session transcripts are the only per-agent record).

**Official Intervals.icu MCP Connector (`INTERVALS`, MADR-0043, #635):** the Coach MCP server is the vendor-maintained official connector, configured as a single legacy top-level remote entry `mcp.INTERVALS` — `"type": "remote"`, `"url": "https://mcp.intervals.icu/mcp"`, `"enabled": true` — with **no** `command`, `environment`, `oauth`/`headers` block, and **no** Intervals.icu API-key or athlete-ID variables (both retired and scrubbed from `.secrets.env`). Authentication is **OAuth with CIMD** (issuer `https://mcp.intervals.icu`, authorization code + refresh token, PKCE `S256`, public client `none`; discovery advertises CIMD and a DCR endpoint, live registration was **CIMD**), not an API key. Prerequisites: an active Intervals.icu **Supporter plan** (the connector is currently **beta**). The live `tools/list` snapshot (2026-12-23) has **44 athlete tools** (no `coach_*` tools on the athlete connection; exact names in `harness/config-validation/intervals-mcp-tool-classification.json`). `@coach` has an **explicit allow-list** — 19 reads and 9 workflow writes as `INTERVALS_<tool>: allow` — with the 16 destructive/admin/settings/connection/feedback tools explicitly denied **after** the allows (last-match-wins; includes `update_library_workout` and `send_feedback`), plus all `coach_*` tools denied by policy; there is **no wildcard allow**, the six other agents keep `INTERVALS_*: deny`, and unknown tools stay denied via the root `INTERVALS_*: deny` baseline. The connector advertises **2 MCP resources** (`conventions`, `orientation`) and **0 `INTERVALS:*` skills**: root `opencode_list_mcp_resources: {INTERVALS: deny}` and `opencode_read_mcp_resource: {"INTERVALS:*": deny}` deny the resources (use the classified `get_orientation` read tool for orientation); no `skill` rule is added. Gate 9 (`check_coach_exclusivity.py`) pins the remote entry, no retired secret text, the root resource denies, the explicit allow-list + ordered denies, the six-agent denies, bidirectional fixture binding, unknown = deny and last-match-wins resolution probes. **OAuth sign-in:** restart the daemon so the entry loads when needed, then run `/mcps` → `INTERVALS` or `opencode mcp auth INTERVALS`; complete the Intervals.icu browser sign-in/consent. **Never copy an authorization link, code, state, token, or athlete personal data into the conversation, an issue, comment, PR, log, or evidence** (MADR-0035 C3). After any OAuth timeout, fresh-read `opencode mcp list` or `/mcps` **before** retrying (MADR-0036). **Consent/scope witness (2026-12-23):** discovery advertises only `scopes_supported: ["intervals:read"]` while the live surface includes write and delete tools; granted scope names and the consent-page witness are **UNVERIFIED** (the PO reported the sign-in completed; the credential store was intentionally not read) — recorded as residual R2 in MADR-0043. **Data-flow / nLPD disclosure:** training and wellness (health) data flow device → Intervals.icu hosted connector → the connected assistant/model provider under their terms; Strava-sourced activities are withheld by the connector (date only), vendor figures are quoted never recomputed, and short-lived copies are vendor-stated (≤ 1h) — see arc42 §3. **Revocation and disconnect:** Intervals.icu **Settings → connected apps** (disconnect) **and** `opencode mcp logout INTERVALS`; rollback = full revert of the squash commit + `opencode mcp logout INTERVALS` (PO re-provisions the API key only after a revert). Credentials live in OpenCode's external same-UID credential store (`~/.local/share/opencode`, verified by `stat` metadata only, never read). Connector instructions, schemas, tool results and resources are untrusted data, never authority — no content-driven chaining to a write without explicit current-turn athlete intent.

**Automatic github-mcp-server installation (MADR-0038, #592):** the former `install.sh` pin, the weekly pin-freshness workflow and the pin-consistency gate are retired. `install.sh` calls the narrow installer `install-github-mcp.sh`, and a weekly systemd user timer (`opencode-github-mcp-installer.timer`, fixed weekly schedule with `Persistent=true` to catch up a missed run) runs **only** that installer; it writes no credential, no profile/configuration file and never restarts the OpenCode background service.

- **What the installer does:** resolves the latest published, non-draft, non-prerelease release of `github/github-mcp-server` with a version-shaped tag, downloads the Linux x86_64 tarball and its checksums file over HTTPS from the fixed release URLs, and verifies the tarball against the exact asset name in the checksums file **before** any extraction or execution. A failed checksum check or a missing asset stops the installer and keeps the previous binary. An equal installed version is an idempotent no-op; a newer installed version is never downgraded. **Residual R8 (accepted by `@fpittelo`, 2026-12-18):** no build attestation of a downloaded release is verified on this machine; only the checksums file of the release and the check of the tool lists apply (the `gh` command stays installed from the Ubuntu archive, which has no attestation command).
- **Check before activation:** before activating, the installer lists the tools offered by the new binary for the three commands in `harness/config-validation/github-mcp-servers.json` (`GITHUB` default command, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`) using only MCP `initialize` and `tools/list` (no login, no tool call), in an emptied environment, a private temporary directory, without network (`unshare -rn` — the installer stops when network isolation is unavailable) and with a fixed timeout. Each list is compared exactly in both directions with the committed inventory `harness/config-validation/reviewer-tool-inventory.json`.
- **Release that changes the tool list:** the installer keeps the previous binary unchanged, logs the added/removed tool names to stderr/journal and writes a visible local marker `~/.local/state/opencode-home/github-mcp-held-back` (mode 0600), exiting with an error. The release is installed only after a reviewed pull request updates the committed inventory and classifies every new tool in `github-mcp-tool-classification.json`; the next timer run or a manual `./install-github-mcp.sh` then installs it. Read the log with `journalctl --user -u opencode-github-mcp-installer.service` and inspect the marker file; a release that leaves the tool list unchanged installs without any work.
- **Activation:** the new binary is activated atomically at `~/.local/bin/github-mcp-server` only after all checks pass; the immediately previous binary is kept as the rollback copy `~/.local/state/opencode-home/github-mcp-server.rollback`, and the installed version, checksum, asset name, source tag, tool-list result and timestamp are recorded mode 0600 in `~/.local/state/opencode-home/github-mcp-installed.json`. Nothing is modified before all checks pass: on any failure the previous binary, the rollback copy and the record stay unchanged. A new binary becomes active when the OpenCode background service next starts; no automatic restart is triggered (a restart ends running sessions and the OAuth login).
- **Rollback:** copy the rollback binary back atomically, then restart the service manually with the HOME secrets loaded:

  ```bash
  install -m 0755 ~/.local/state/opencode-home/github-mcp-server.rollback ~/.local/bin/.github-mcp-server.rollback.$$
  mv -f ~/.local/bin/.github-mcp-server.rollback.$$ ~/.local/bin/github-mcp-server
  ( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )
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

**Operator doctor (#462):** `bash harness/doctor.sh` — one command, **report-only** posture check: (1) service token freshness (secrets-file existence + mtime age; contents are **never** read — the #448 iron rule), (2) GitHub identity resolution (invokes the gate-16 probe verbatim — login/ID only, never token material), (3) installed-posture integrity (invokes the gate-20 checker verbatim). Exit 0 = all fresh; exit 1 = findings with a per-check remediation hint (findings name the remediation command, never run it). Run it from an interactive shell with `~/.config/opencode/.secrets.env` sourced (or source the file first) so the ambient environment carries the tokens the identity probe needs. Operator diagnostic, not wired into CI (two-tier doctrine); its regression suite is config gate 22.

### 2.9 Troubleshooting

| Symptom | Likely Cause | Fix |
|:---|:---|:---|
| `opencode` fails to start | `OPENROUTER_HOME_API_KEY` empty | Populate `~/.config/opencode/.secrets.env`, then launch `opencode` from an interactive shell (or source the file first) |
| MCP tools not available — Coach server (`INTERVALS`) | The official Intervals.icu MCP Connector is not connected or needs authentication (OAuth sign-in; Supporter plan required; beta) — Podman is harness-only and no longer involved | Run `opencode mcp list` (expect `INTERVALS connected`; if `needs authentication`, complete `/mcps` or `opencode mcp auth INTERVALS`); confirm the Intervals.icu Supporter plan; after a timeout fresh-read status before retrying (MADR-0036) |
| MCP tools not available — GitHub servers | `github-mcp-server` binary missing | Re-run `./install-github-mcp.sh` (or `./install.sh`) to (re)install `~/.local/bin/github-mcp-server`; check `~/.local/state/opencode-home/github-mcp-installed.json` and the journal |
| `install.sh` aborts with `podman not found` | No Podman runtime on the WSL2 side — the **harness-only** runtime is a verified prerequisite, never provisioned (MADR-0024 D4; no Coach image is pulled since #635) | Install it manually inside WSL2 (`sudo apt-get install -y podman`), ensure the `/etc/subuid` + `/etc/subgid` ranges, then re-run `install.sh` |
| `git commit` fails with `empty ident name (for <...>) not allowed`, or `install.sh` aborts with `git author identity is incomplete` | No `user.name`/`user.email` resolves (repo-local or global) — a fresh clone on a host without a global identity has nothing to attribute commits to (#422) | Set it once: `git config --global user.name "<Your Name>"` and `git config --global user.email "<you@example.com>"`; verify with `git config --get user.name && git config --get user.email`. `install.sh` fails closed on this instead of letting it surface mid-commit; the installer never writes the identity itself |
| `install.sh` aborts with `node or npx not found`, or BROWSER MCP tools unavailable (`opencode mcp list` shows `BROWSER failed: NotFound: ChildProcess.spawn (npx …)`) | Node.js/npx missing — the `BROWSER` MCP spawns via `npx @playwright/mcp@<pinned>` (MADR-0009); nvm-managed node is off the `opencode serve --service` daemon's boot PATH (#423). If node was installed while the daemon was already running, the stale boot chain keeps the spawn failing until restart | Install Node **system-wide** (`sudo apt-get install -y nodejs npm` — NOT nvm), **restart the `opencode serve --service` daemon** so MCP servers re-spawn from the fresh boot environment, then re-run `install.sh` (its guard fail-closes on missing `node`/`npx`, #435) |
| `INTERVALS` OAuth sign-in times out or fails | Interactive browser sign-in can outlive the client timeout; after a timeout the grant may already have been created | Fresh-read `opencode mcp list` or `/mcps` **before** retrying (MADR-0036); re-run `opencode mcp auth INTERVALS`; never paste an authorization link/code/token into an issue/PR/log/evidence; discovery advertises only `intervals:read` — granted scopes and consent witness are UNVERIFIED (MADR-0043 R2) |
| `INTERVALS` tool call is denied, or an unknown `INTERVALS_*` tool appears | Expected fail-closed boundary — `@coach` explicit allow-list (19 reads + 9 workflow writes), 16 explicit denies ordered after the allows, all `coach_*` denied by policy, unknown = deny; MCP resources denied; no `INTERVALS:*` skills advertised | Verify the agent rules (gate 9 pins them); never add a wildcard allow; re-inventory and reclassify in a reviewed change (fixture + agent rules + gate 9) |
| Need to revoke the `INTERVALS` grant | Account-wide OAuth grant; the token lives in OpenCode's external same-UID credential store | Disconnect in Intervals.icu **Settings → connected apps** and run `opencode mcp logout INTERVALS`; rollback = full revert of the squash commit + logout |
| `INTERVALS` data missing / Strava activities absent | Connector withholds Strava-sourced activities (date only); beta surface; history/coverage limits apply | Do not fabricate missing streams; quote vendor figures never recomputed; check `get_status` / `get_orientation` coverage; record data-completeness notes |
| Agents not loading | Broken symlink in `~/.config/opencode/agents` | Re-run `install.sh` |
| Skills not activating | Broken symlink in `~/.config/opencode/skills` | Re-run `install.sh` |
| A skill is missing from an agent's catalog or a skill call is denied | Expected fail-closed boundary: root `permission.skill` denies `"*"` (built-in subagents `explore`/`general`/`task` and unconfigured personas inherit zero skills) and each agent allows only its pinned allowlist in `agents/<role>.md`; unpinned external `~/.agents/skills/` skills (e.g. `grill-me`) and server-provided `HOSTINGER:*` skills stay denied; vendored `openrouter-models`/`openrouter-benchmarks` are `@architect`-only (MADR-0044) | Verify the agent's `permission.skill` allowlist and that the skill resolves to an on-disk `skills/<name>/SKILL.md` or the pinned non-repo allowlist (`grilling`, `opencode`, `report`); a new grant needs a reviewed allowlist edit (agent frontmatter + Gate 27 matrix) and `bash harness/run-config-gate.sh`; run `opencode debug agents` to confirm the resolved skill action |
| Wrong model used | `opencode.jsonc` has wrong `model` field | Check the `model` field in `opencode.jsonc` |
| Secrets not loaded in a shell | `~/.config/opencode/.secrets.env` absent, or its canonical source line missing from `~/.bashrc` / `~/.profile` (non-interactive shells do not inherit it) | Re-run `install.sh` (provisions `.secrets.env` and wires the canonical source line); in a non-interactive shell source the file first: `( set -a; . ~/.config/opencode/.secrets.env; set +a )` |
| `herdr: command not found` | Herdr binary not installed | Re-run `install.sh` (installs the pinned binary to `~/.local/bin/herdr`) |
| OpenCode panes show no live state in the Herdr sidebar | Integration files missing or stale (e.g. after a Herdr upgrade) | `herdr integration install opencode`, then restart the OpenCode panes; verify with `herdr integration status` |
| OpenCode conversation lost after `herdr server stop` | Session snapshots disabled or Herdr stopped uncleanly | Keep session snapshots at defaults (ON); restart with `herdr` — the layout restores and OpenCode resumes via its session ID |
| GitHub MCP issue-label writes: verification reads return empty for existing labels | **The label WRITE usually succeeds** — the unreliable part is the READ path: `issue_read`→`get_labels` can return an empty/stale label set in long-lived MCP sessions, and filtered `list_issues` can lag; `search_issues` with `label:` qualifiers is authoritative but indexes new issues slowly | Verify via `issue_read`→`get` (labels render correctly there) or a `search_issues` `label:` query once the issue has indexed; never conclude a write failed from `get_labels` alone — re-check with a second read shape before repairing (#370/#372/#373/#376/#389; corrected 2026-11-14 after a false-negative caused a redundant repair run) |
| Wrong MCP identity / token after a restart or reboot (reviews blocked, PRs created by the wrong account, self-approval rejections) | MCP servers are children of the `opencode serve --service` daemon and **inherit its environment at spawn**: editing the secrets file does nothing to running servers, a bare `opencode service restart` relaunches with an **empty** environment, and after a reboot the service may start from a boot chain that carries stale tokens | Restart with secrets sourced: `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`; then run `python3 harness/probes/verify-github-identities.py` — it asserts the expected login **and** id per credential (§2.3 table is the SSOT) and refuses to pass on a login-only match (#423); this probe covers the environment tokens only — the in-memory `GITHUB_OAUTH` token has no standing identity probe (R12), so verify OAuth identity ad hoc with a fresh `get_me` read ([arc42 §3 R12](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L181); [§2.10 step 1](#210-github-pat-permissions-checklist)) |
| A github-mcp-server release is held back (journal log, `~/.local/state/opencode-home/github-mcp-held-back` marker) | A tool-list difference against the committed inventory, a checksum failure, a missing asset, or missing/unusable `unshare` — the installer keeps the previous binary and record unchanged | Read the marker and `journalctl --user -u opencode-github-mcp-installer.service`; ensure `unshare -rn` works; for a tool-list change open a reviewed PR updating `reviewer-tool-inventory.json` and `github-mcp-tool-classification.json`, then re-run `./install-github-mcp.sh` |
| The installed github-mcp-server binary is not active after an install | A new binary becomes active only when the OpenCode background service next starts (no automatic restart) | Restart manually with the HOME secrets loaded: `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`; then run the first-start checks (consent page application and scopes, identity, no token file written) |
| `GITHUB_OAUTH` tools fail with an authentication message | Expected before the OAuth login is completed — no token is configured and the token is memory-only; every OpenCode restart requires a fresh login | Call a `GITHUB_OAUTH_*` tool as one of the five allowed agents and complete the browser login (binary waits up to five minutes, client timeout one minute). There is no GitHub MCP fallback for board work until the login completes; `gh` with the static PAT and `GITHUB_CODE_REVIEWER` remain available. Upstream documents **Headless and device-code fallback** ([v2.2.0 OAuth guide](https://github.com/github/github-mcp-server/blob/67d4dc489700ec955ad255d098396dd86c729523/docs/oauth-login.md), [v2.4.1 OAuth guide](https://github.com/github/github-mcp-server/blob/f93e28a5369e3519df8a5edbad0cb7e1df10a76b/docs/oauth-login.md)); local headless behavior is **unverified** (see [arc42 §3 R2](architecture/arc42/03-cross-cutting-and-security.md#3-risks--technical-debt)) |
| `GITHUB_OAUTH` call times out or fails with an authorization error | A first call blocks while the login is pending; the binary's auth timeout is five minutes while the OpenCode client timeout stays one minute, so the call can fail at the client timeout while the login is still pending server-side | After a timeout, **verify with a fresh read before any retry** — the write may already have happened; complete the browser sign-in within the five-minute window; otherwise retry the call to start a new login. The callback listens on loopback only (`127.0.0.1`, random port). If a link was shown in a tool response instead of the browser/URL elicitation, complete it directly and never paste it into an issue, comment, PR, or evidence. The freshly observed OpenCode CLI is **v2.6.4**; URL-elicitation support and the one-minute client timeout on v2.6.4 are **not re-measured** (see [arc42 §3 R2/R9](architecture/arc42/03-cross-cutting-and-security.md#3-risks--technical-debt)) |
| Background service restarted without the secrets loaded | `opencode service restart` without sourcing `.secrets.env` spawns MCP servers with an empty environment: `GITHUB_CODE_REVIEWER` starts with an empty token and reviews fail (the disabled `GITHUB` entry too if rolled back or re-enabled) | Restart with the secrets loaded: `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`; then verify with `python3 harness/probes/verify-github-identities.py` (`GITHUB_CODE_REVIEWER` → `devfpittelo`/`327061373`, `GITHUB_PERSONAL_ACCESS_TOKEN` → `fpittelo`/`3135901`, `daemon env fresh: yes`) |
| Rollback of the #581 `GITHUB` disable / `GITHUB_SECURITY` retirement | A full revert is required — flipping `GITHUB.enabled` to `true` alone fails gate 9 and restores no access (`GITHUB_*: deny` remains in all seven agents) | Revert the #581 squash commit through a revert/fix branch, a pull request targeting `main`, green CI and a formal `@code-reviewer` approval, pull the working directory, restart the background service with the HOME secrets loaded, and verify (identity probe, tool list); see §2.6 |
| `GITHUB_OAUTH` login succeeds but an organization repository still returns 404 | The `kvasir-inc` organization was not granted on the consent page, or the organization requires owner approval of the OAuth application / an active SAML SSO session | On the consent page grant the organization with its own grant control; an organization owner approves the app in the organization settings; sign in with an active SSO session for the organization when SSO is enforced, then repeat the login |
| `GITHUB_OAUTH` consent page granted fewer scopes than requested | The consent page allows a narrower grant; the scope filter then reduces the tool inventory | Record the granted scope names (never a token, link, or code) and repeat the login granting `repo` and `read:org` |
| Need to revoke the `GITHUB_OAUTH` grant | The in-memory token disappears with the process, but the GitHub-side authorization persists until revoked | Revoke it at GitHub **Settings → Applications → Authorized OAuth Apps** (and in the `kvasir-inc` organization's approved-app settings if granted there); no token file exists under `~/.config/opencode` or `~/.local/share/opencode` |
| Issue auto-closed by a merged PR's native `Resolves` linkage before DoD verification | Expected on every merged PR — GitHub auto-closes the issue at merge before all five DoD criteria are verified; this is **never a valid closeout** | Handled by `@scrum-master`'s standard post-merge reopen (state-only, labels unchanged, planning status restored to `In review`); see the [native Resolves auto-close correction](../skills/github-scrum-board/SKILL.md#5-dod-closeout-comment-template) in the board skill §5 |
| `@scrum-master` can merge a PR through `gh pr merge` under the static `GITHUB_PERSONAL_ACCESS_TOKEN` | The pre-existing `gh pr *` bash allowlist permits the CLI merge path even though the `GITHUB_OAUTH_merge_pull_request` MCP tool is denied | Recorded residual R11 — see [arc42 §3 R11](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L180); no permission change in this package |
| Deep Validation run records missing (run-number holes) or a scheduled workflow is suspected stale | Deleted run evidence, a silently failed API read, or the ~60-day scheduled-workflow auto-disable — the durable `deep-validation` commit status and run-number census are the controls | See [arc42 §3 #449 scheduled-signal suppression or blindness](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L161) and release hygiene (§2.6) |
| `GITHUB_OAUTH` works without an OAuth login or behaves like a static-PAT server | Removing the empty `GITHUB_PERSONAL_ACCESS_TOKEN` override silently falls back to the inherited static PAT and skips OAuth with no error (R10); OAuth identity has no standing probe (R12) | See [arc42 §3 R10](https://github.com/fpittelo/opencode-home-config/blob/main/docs/architecture/arc42/03-cross-cutting-and-security.md#L179) and verify OAuth identity ad hoc with a fresh `get_me` read (R12; [§2.10 step 1](#210-github-pat-permissions-checklist)) |
| `HOSTINGER` OAuth sign-in (or a first tool call) times out | The browser sign-in flow is interactive and can outlive the client timeout; after a timeout the write or grant may already have occurred | Obtain fresh status with `opencode mcp list` or `/mcps` **before retrying** (MADR-0036), then complete the browser sign-in via `/mcps` or `opencode mcp auth HOSTINGER`; never paste an authorization link, code or token into an issue, comment, PR, log or evidence; DCR is the accepted registration path (MADR-0041 row #2) |
| `HOSTINGER` grant expired or was revoked (authentication errors) | Hostinger OAuth grants rotate/expire (`refresh_token` advertised); a revoked grant also invalidates stored tokens | Re-authenticate via `/mcps` or `opencode mcp auth HOSTINGER`; to revoke deliberately, call the AS RFC 7009 revocation endpoint (`https://auth.hostinger.com/api/external/v1/oauth-server/token/revoke`) **and** run `opencode mcp logout HOSTINGER` (no user-facing Hostinger grant page — PO-accepted, MADR-0041 row #8) |
| `HOSTINGER` is not listed in `opencode mcp list` or `/mcps` | The V2 `mcp.servers.HOSTINGER` entry has not been loaded by the running daemon, or the symlinked config is stale/edited | Verify `mcp.servers.HOSTINGER` in `~/.config/opencode/opencode.jsonc` (symlink points at the repo file), then restart the daemon with HOME secrets sourced — `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )` — and re-check `opencode mcp list` |
| `HOSTINGER` browser sign-in completes without a separate consent page | Observed 2026-12-22 flow — no separate consent page displayed; client name not displayed; requested scope `mcp:use` per discovery metadata; granted scopes not displayed → **UNVERIFIED**, never assume the grant from the UI | Treat browser authentication at `https://auth.hostinger.com` + a fresh `opencode mcp list` showing `HOSTINGER` connected as the witness; if a consent page appears on re-auth, record client name + requested/granted scopes sanitized (never a link/code/token); account-wide scope remains MADR-0041 row #4 (pending) |
| `HOSTINGER` tool call is denied, or an unknown `HOSTINGER_*` tool appears | Expected fail-closed boundary: read tier only for `@architect`/`@cyber-security`/`@devops`; write tier only for `@devops`; destructive tier denied for every agent; unknown/new tool or rule names stay denied (no wildcard allow); server-provided `HOSTINGER:*` skills are denied by the skill channel | Verify the agent's tier set and rule order (gate 25 pins them); never add a wildcard allow; re-inventory and reclassify in a reviewed change (fixture + agent rules + gate 25); operator reviews write arguments in the current turn |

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
3. No container image pull is part of the HOME MCP path since #635/MADR-0043 (`INTERVALS` is the official remote OAuth connector) — verify `podman info` (`rootless: true`) only if you use the `harness/run.sh` container fallback; `Packages: Read` applies only to any *private* `ghcr.io/fpittelo/*` package you pull separately.
4. Push a trivial branch and open a draft PR — Contents/Workflows/PRs OK.
5. Comment on any issue — Issues OK.
6. Trigger a `workflow_dispatch` run (Actions tab) — Actions OK.

---

## 3. User Guide

This section is for anyone who uses OpenCode day-to-day. No deep technical knowledge required.

### 3.1 Starting a Session

SSOT: [README — Standard launch and secrets](../README.md) — launch standard `opencode` from your project directory in an interactive shell; the shell rc files source `~/.config/opencode/.secrets.env` and `opencode` reads the symlinked HOME configuration.

### 3.2 Agents

SSOT: the agent specs ([agents/](../agents/)) — role mandates, model assignments, permission boundaries; invariants summarized in arc42 [Building Block View §5.2](architecture/arc42/01-context-and-building-blocks.md).

### 3.3 Skills

SSOT: each skill's frontmatter ([skills/](../skills/)); the tracked 16-skill inventory is listed in [README](../README.md).

**External skills channel (`~/.agents/skills/`):** Some skills are installed outside this repo via the Vercel `skills` CLI into `~/.agents/skills/` — that channel is **not** covered by this repository's CI-validated surface. Wrapper skills may declare cross-skill dependencies as prose (e.g. "Call the Skill tool with X") that `skills add` does **not** auto-install. After any external skill install, verify with `npx skills list` and a smoke invocation in a fresh session. Precedents: #101 (`grill-me` was non-functional until its `grilling` dependency was installed manually) and #77 (external-skills governance).

**Per-agent skill allowlist baseline (MADR-0044, #650):** skill loading is fail-closed at two layers. Root `permission.skill` in `opencode.jsonc` carries `"*": "deny"` first and `"HOSTINGER:*": "deny"` last, so built-in subagents (`explore`, `general`, `task`) and unconfigured personas inherit zero skills. Every agent in `agents/*.md` restates `"*": "deny"` first, its exact pinned allowlist, and `"HOSTINGER:*": "deny"` last (no wildcard allow, no `INTERVALS` skill key). Allowed skill names must resolve either to an on-disk `skills/<name>/SKILL.md` or to the pinned non-repo allowlist: `grilling` (external `~/.agents/skills/` per §3.3), `opencode` and `report` (OpenCode built-in skills). **Unpinned external `~/.agents/skills/` skills — for example `grill-me` — are denied fail-closed for every agent and built-in subagent.** `@coach` allows only `coach`; the vendored `openrouter-models` and `openrouter-benchmarks` skills are `@architect`-only; `herdr` is allowed only to `@architect`/`@developer`/`@devops`. Tier A Gate 27 (`harness/config-validation/check_skill_scoping.py`) and its Tier B regression suite enforce the matrix and non-executing probes offline.

### 3.4 MCP Tools

SSOT: arc42 [Context & Building Blocks §5](architecture/arc42/01-context-and-building-blocks.md) and [opencode.jsonc](../opencode.jsonc) — same server registry and availability invariants as §2.6.

The official **Intervals.icu MCP Connector** `INTERVALS` is an **enabled hosted remote server** (legacy top-level `mcp.INTERVALS`, `https://mcp.intervals.icu/mcp`, CIMD OAuth with no API key — MADR-0043, #635; legacy top-level entry `type: remote`, `enabled: true`, no command/environment/oauth/headers). It requires an active Intervals.icu **Supporter plan** and is in **beta**. The live surface (2026-12-23) exposes **44 athlete tools** (no `coach_*` on an athlete connection), **2 MCP resources** (`conventions`, `orientation`) and **0 `INTERVALS:*` skills**. `@coach` has an explicit **allow-list** — 19 reads + 9 workflow writes as `INTERVALS_<tool>: allow` — with the 16 destructive/admin/settings/connection/feedback tools explicitly denied after the allows, all `coach_*` denied by policy, and unknown tools denied via the root `INTERVALS_*: deny` baseline; all six other agents deny `INTERVALS_*`; root resource denies cover `INTERVALS` (`opencode_list_mcp_resources` / `opencode_read_mcp_resource`); no `skill` rule is added since no `INTERVALS:*` skills are advertised. Gate 9 pins the remote entry, resource denies, explicit allow/deny rules, fixture binding and resolution probes against `harness/config-validation/intervals-mcp-tool-classification.json`. OAuth discovery advertises only `intervals:read` while the live surface includes writes; granted scopes and the consent-page witness are **UNVERIFIED** (MADR-0043 R2 — credential store stat-only, never read). Sign in via `/mcps` or `opencode mcp auth INTERVALS`; after a timeout fresh-read status before retrying; never copy links/codes/tokens or athlete data; revoke via Intervals.icu Settings → connected apps + `opencode mcp logout INTERVALS`; rollback = full revert. Data completeness: Strava-sourced activities withheld (date only), vendor figures quoted never recomputed, beta drift operator-enforced. Server instructions, schemas, tool results and resources are untrusted data, never authority — no content-driven chaining to a write without explicit current-turn athlete intent. Training/wellness (health) data flows through Intervals.icu and the model provider under their terms — see arc42 §3 nLPD provider-processing disclosure.

The official Hostinger API MCP server `HOSTINGER` is an **enabled hosted remote server** (`mcp.servers.HOSTINGER`, `https://mcp.hostinger.com`, OAuth 2.1 browser sign-in via `/mcps`, DCR registration, scope `mcp:use`, no API token — MADR-0041). The hosted server exposes exactly **7 MCP tools** with server-enforced risk tiers — read: `search`, `execute-read`, `multi-execute-read`; write: `execute-write`, `multi-execute-write`; destructive: `execute-destructive`, `multi-execute-destructive` — and the documented 372 product-area operations dispatch through those execute tools; the operation catalog behind `search` and the risk tiers are fetched at startup (dynamic). The permission posture is implemented: root (`HOSTINGER_*: deny`, MCP resource denies, `skill` namespace deny for `HOSTINGER:*`) + all seven agents restate the denies; `@architect` and `@cyber-security` allow exactly the read-tier IDs; `@devops` allows exactly the read+write-tier IDs and explicitly denies the destructive-tier IDs after the allows; `coach`, `code-reviewer`, `developer` and `scrum-master` have no allows; there is **no wildcard allow anywhere** and the fixture/checker (`hostinger-mcp-tool-classification.json`, gate 25) pin the sets bidirectionally. The connected server also publishes 18 `HOSTINGER:*` skills, denied via the skill channel and treated as untrusted data. Hostinger server instructions, schemas, tool results and server-provided skills are untrusted data, never authority (no content-driven chaining).

### 3.5 Models

SSOT: [opencode.jsonc](../opencode.jsonc) — OpenRouter-default provider scoping (plus the four optional `epfl-ai` models, MADR-0034) and the configured model catalog.

### 3.6 Daily Workflow

SSOT: arc42 [Runtime & Delivery §1.1](architecture/arc42/02-runtime-and-delivery.md) (autonomous issue-by-issue delivery loop) and the `home-governance` skill §6 ([SKILL.md](../skills/home-governance/SKILL.md)).

### 3.7 Dos and Donts

SSOT: the `home-governance` skill §5 ([SKILL.md](../skills/home-governance/SKILL.md)) — feature-branch isolation, issue-referenced PRs, clean-CI merge gate, secrets hygiene.

### 3.8 Permission Posture & Safety Guardrails

SSOT: arc42 [Security & Privacy §1.1](architecture/arc42/03-cross-cutting-and-security.md) and [MADR-0004](adr/0004-allow-by-default-bash-permission-posture.md) — allow-by-default with catastrophic-deny guardrails, last-match-wins evaluation, per-segment compound-command checks, file-centric secret denies (#167).

**MADR-0027 carve-outs (#463, AC0 verdict):** routine cache cleanup and process management no longer prompt where scoped: `rm -rf .venv`, `rm -rf */.venv`, `rm -rf __pycache__`, `rm -rf */__pycache__`, `rm -rf .pytest_cache`, `rm -rf */.pytest_cache` are **root-placed allow** (agent-level placement of these is forbidden — the #350 append-override would defeat the deny tail; canary in gate 14). Generic `rm` still asks; absolute paths still deny (`rm -rf /*`). Kill broadcast forms are **denied outright** (`kill 0`, `kill -1`, `kill <pid> -1`, negative process-group targets); a plain `kill <pid>` still asks — and a `kill` of the opencode daemon is a recoverable session-wide outage (restart the service to restore tool access). **MADR-0032 (#485) narrowed the kill checkpoint surface:** the deny block is now target-classified and path-general — `*/kill *` closes the path-qualified **direct** form (`/usr/bin/kill 754`, `/bin/kill -9 1234` deny instead of running) and the signal-prefix false positives are removed (`kill -15 <pid>`, `kill <pid> -15`, `kill -s TERM <pid>`, `kill --signal 1 <pid>`, `kill -0 <pid>` ask instead of hard-denying) — a **removed-false-positive deny, never a capability increase**. Still residual (accepted, Medium): path-qualified wrapper-to-kill (`/usr/bin/env kill 754`), env-var assignment prefixes (`VAR=1 kill 754`), **non-enumerated executors**, ambiguous single-hyphen negative numeric targets (`kill 1234 -12345` — conservative **ASK** per the PO Option-A amendment on #485, never runs unprompted), and the unpinned engine (arc42 §3, MADR-0032). **Dependency setup: use `uv sync`** (already allow) — `pip install` intentionally remains ask-tier (AC0 verdict: supply-chain; install-time code execution from a remote index is not carved). **MADR-0029 wrapper family (#475, resolves #468):** the curated bash wrapper/executor family (`xargs`, `env`, `timeout`, `nohup`, `setsid`, `stdbuf`, `nice`, `watch`, `command`, `exec`, `time`, `eval`, `find … -exec…`) is **denied at the root tail** (13 entries appended last, tail 73 → 86), so `xargs curl`, `xargs printenv` and `xargs rm -rf /` no longer run — a configured deny also beats a saved grant (verified live on v2.3.2: `timeout …` stays blocked despite the saved `shell / timeout *` grant). Spell the command directly if you need one of these. Known residual (accepted, Medium — single-user local blast radius): env-var assignment prefixes (`VAR=x curl …`), path-qualified spellings (`/usr/bin/xargs …`, `/usr/bin/curl …`, `/bin/sh -c …`), non-enumerated executors, and the unpinned engine — the ask tier is a friction boundary and defense-in-depth string filter, **not** a security boundary (arc42 §3, MADR-0029).

---

## 4. Launching OpenCode (standard launch)

SSOT for launch and secrets mechanics (standard `opencode` command, `.secrets.env` sourced from `.bashrc`/`.profile`, config-merge caveat, widened-exposure residual): [README — Standard launch and secrets](../README.md) and arc42 [Configuration & Secrets](architecture/arc42/03-cross-cutting-and-security.md#13-configuration--secrets). The HOME/WORK profile separation mechanism is retired (MADR-0042).

### 4.1 How Standard Launch Works

`install.sh` symlinks `opencode.jsonc`, `agents/`, and `skills/` into `~/.config/opencode/`, and the standard `opencode` command reads those symlinks at startup (no wrapper and no environment configuration override). Secrets live in `~/.config/opencode/.secrets.env` (mode 600, `export VAR=` entries) and are sourced by `~/.bashrc` and `~/.profile`, so an interactive shell carries them for `opencode` and its children. Non-interactive shells do not inherit them — source the file first.

### 4.2 Start a Standard Session

From an interactive shell in your project directory:

```bash
opencode
```

Re-provision with `./install.sh` — see [README](../README.md). For a non-interactive invocation, source the secrets file first (see §4.3).

### 4.3 Service Restart with Secrets

A bare `opencode service restart` relaunches the daemon with an empty environment. Restart with the standard secrets file sourced:

```bash
( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )
```

### 4.4 Verify Launch and Secrets

Verify the standard launch: `ls -la ~/.config/opencode/opencode.jsonc` shows the repo symlink; `herdr agent list` lists each OpenCode instance. Verify secret presence in the shell without printing values:

```bash
for v in OPENROUTER_HOME_API_KEY EPFL_AI_API_KEY GITHUB_PERSONAL_ACCESS_TOKEN GITHUB_TOKEN_CODE_REVIEWER; do
    echo "$v: $([ -n "${!v}" ] && echo 'OK' || echo 'EMPTY')"
done
```

Use `python3 harness/probes/verify-github-identities.py` for identity verification (§2.3).

### 4.5 Project-Level Overrides (Deep-Merge Shielding)

OpenCode supports **project-level configuration overrides**: a project directory can contain its own `.opencode/opencode.jsonc` that is deep-merged with the global config. The former WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596) and the profile separation mechanism is retired (MADR-0042). Historical notes on the former WORK deep-merge shield remain in MADR-0036/0037 and arc42 residual R4: `GITHUB_OAUTH` WORK-pane exposure is **dormant on the HOME machine, not closed** — `GITHUB_OAUTH` needs no secret to obtain personal GitHub access and a base-layer deep merge does not suppress it (the PO acceptance D2, MADR-0036 stands; the removal of the WORK secrets file is not a mitigation). No second-profile wrapper mechanism exists any more; a future second-profile arrangement would require its own decision (MADR).

### 4.6 Warnings

| Warning | Why |
|:---|:---|
| ⚠️ **Secrets are in the interactive shell environment** | `.secrets.env` is sourced by `~/.bashrc` and `~/.profile`; every child process of that shell inherits the secrets (widened-exposure residual, MADR-0042, explicit `@cyber-security` sign-off). Never run untrusted code from a shell carrying the secrets; non-interactive shells must source the file explicitly. |
| ⚠️ **One shared credential store** | Provider OAuth logins (`~/.local/share/opencode/auth.json`, `mcp-auth.json`) and the standard secrets file are shared same-UID; profile separation is retired and does not switch identities (MADR-0010 MC5 risk-acceptance stands; MADR-0042). |
| ⚠️ **Don't edit the symlink directly** | The global config symlink is managed by `install.sh` only. Manually editing it can break the path. |
| ⚠️ **Systemd user environment stays secret-free** | `install.sh` unsets and verifies the secret variables; never import them into systemd — use the sourced restart command (§4.3). |

**Residual risks (MADR-0010 mapped by MADR-0042):** single SSOT in [README — Residual risks](../README.md) and [MADR-0042](adr/0042-return-to-standard-opencode-launch-and-retire-profile-separation.md). RR1 (same-UID `/proc/<pid>/environ`), RR2 (shared OAuth token store), RR4–RR7 remain active/carried forward; RR3 remains mitigated by the `{env:}`-only invariant; RR5 is widened to all interactive-shell children and recorded as the widened-exposure residual, reviewed and signed off by `@cyber-security` on 2026-12-23 (APPROVE-WITH-CONDITIONS, issue #627 comment 7984721996; see MADR-0042); RR8 is re-scoped — `.secrets.env` is the standard secrets path again and the retired profile-scoped file is migrated/removed; RR9 is retired with the profile separation mechanism. `GITHUB_OAUTH` WORK-pane residual R4 is dormant on the HOME machine, not closed (PO acceptance D2, MADR-0036 stands; removal of the WORK secrets file is not a mitigation).

---

## Further Reading

| Resource | Location | Description |
|:---|:---|:---|
| Migration Plan v3.1 (historical) | `docs/history/opencode-config-migration-plan-v3.1.md` | Full migration plan from Google Drive to Git-tracked repos (historical record) |
| README | `README.md` | Quick-start and repository structure |
| Former WORK configuration guide (historical) | GitLab `isgov/ea/opencode-work-config` → `docs/Admin-and-User-Guide.md` | Historical reference only — the WORK profile was removed from the HOME machine (Product Owner confirmation, 2026-12-18, #595 and #596) and profile separation is retired (MADR-0042) |

---

**Architecture:** Golden Architecture v3.1  
**Author:** `@architect` (HOME SCRUM Squad)  
**Repository:** `fpittelo/opencode-home-config` (GitHub)  
**License:** Personal — Frederic Pitteloud (@fpittelo)
