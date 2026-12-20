# Runtime & Delivery

*Status: consolidated from arc42 §6–§7 (seeded Sprint 03, STORY-02 #59; 3-view consolidation #342).*

## 1. Runtime View

*Lifecycle & DoD canon: `home-governance` §5–§7 — SSOT.*

### 1.1 Scenario: Autonomous Issue-by-Issue Delivery Loop

**Trigger:** a sprint marker issue is active with at least one `status::ready` issue, and @fpittelo has authorized the loop.

```mermaid
sequenceDiagram
    participant SM as @scrum-master
    participant DEV as @developer
    participant CR as @code-reviewer (@devfpittelo)
    participant GH as GitHub (board + CI)

    SM->>GH: Pick first open status::ready child in marker sub-issue order (DoR check, WIP limit 1)
    SM->>GH: label → status::in-progress + kickoff comment
    DEV->>GH: branch feature/<issue#>-<slug> off main
    DEV->>DEV: implement (TDD where applicable) + local pre-flight (0 warnings)
    DEV->>GH: open PR → main (Resolves #N)
    DEV->>GH: label → status::review (PR targets main, required CI green)
    CR->>GH: inspect diff, verify ACs, record formal decision only (as @devfpittelo)
    DEV->>GH: squash-merge PR into main after APPROVE + green CI (label stays status::review)
    SM->>GH: verify 5-point DoD incl. exact-SHA DV, post closing summary, label → status::done, close issue
    SM->>SM: trigger next Ready story (WIP limit 1, only if trunk DV is not red)
```

**Postconditions:** issue closed with full traceability (squash SHA, PR, CI run, review links); `main` advanced by exactly one squash commit. The PR author never sets `status::done`; `@scrum-master` is the sole closeout owner (canonical transition table: `github-scrum-board` §2).

**Asynchronous Deep Validation (MADR-0028):** a merged issue awaiting DV evidence remains `status::review`; the next issue may dispatch while the predecessor awaits DV **only if trunk DV is not red**. A red trunk DV pauses all new dispatches (fail-closed) until green. No issue is set to `status::done` or closed until all five DoD criteria, including exact-SHA DV and the closing summary, exist.

**Failure modes:** pre-flight or CI failure → developer self-remediation (max 3 attempts, then `blocker::active` escalation to @architect per the circuit breaker).

### 1.2 Scenario: Release (human-gated, tag-from-trunk — MADR-0017)

**Trigger:** all sprint deliverables merged into `main`.

1. @fpittelo grants the release approval — **one explicit approval per release before tagging** (`home-governance` Rule 5 — SSOT).
2. @devops creates the release tag `vX.Y.Z` on `main` and publishes the GitHub Release via native `gh release create` (MADR-0020). No promotion PRs exist (MADR-0017 supersedes MADR-0012's promotion protocol).
3. @scrum-master runs board hygiene (audit, label cleanup, sprint-marker close with 3-bullet retro section, next-sprint marker creation — MADR-0013; standalone retrospective issue only on major incident, #339).

### 1.3 Scenario: Architecture Change → Documentation Update

**Trigger:** any change to agents, skills, MCP servers, or policies.

1. @architect identifies affected arc42 sections via the update-trigger table (`arc42-documentation` skill §4).
2. The arc42 update travels **in the same feature branch and PR** as the change.
3. @code-reviewer verifies documentation parity alongside the code/config change.

### 1.4 Scenario: GITHUB_OAUTH OAuth login (MADR-0035, #573; five-agent access MADR-0036, #576)

**Trigger:** any of the five OAuth-enabled agents (`architect`, `cyber-security`, `developer`, `devops`, `scrum-master`) calls a `GITHUB_OAUTH_*` tool in an OpenCode session where `GITHUB_PERSONAL_ACCESS_TOKEN` is exported (the normal HOME setup).

```mermaid
sequenceDiagram
    participant A as OAuth-enabled agent (OpenCode)
    participant M as github-mcp-server (stdio, GITHUB_OAUTH)
    participant B as Browser
    participant G as GitHub

    A->>M: first GITHUB_OAUTH_* tool call (no token in server env)
    M->>M: empty override GITHUB_PERSONAL_ACCESS_TOKEN="" activates OAuth path
    M->>M: start loopback callback listener 127.0.0.1:<random port> (5-min binary timeout)
    M->>B: auto-open authorization URL (fallback: OpenCode URL elicitation, last resort tool response)
    B->>G: consent page — @fpittelo grants scopes and organization (kvasir-inc)
    G->>B: redirect to loopback callback with code (state validated)
    B->>M: callback code
    M->>G: PKCE S256 token exchange (embedded public client, no secret flag)
    G-->>M: access token (+ refresh token when issued) kept in memory only
    M-->>A: tool call succeeds (blocked call had waited up to 5 min, OpenCode client timeout is 1 min)
```

**Postconditions:** the call succeeds under the signed-in `@fpittelo` identity (including organization repositories granted on the consent page); no token file is written to `~/.config/opencode` or `~/.local/share/opencode`; the token lives in the server process memory until that process exits. Every OpenCode restart spawns a new process and therefore requires a fresh login; before login, calls fail with an authentication message and there is **no GitHub MCP fallback** for board work (`GITHUB_CODE_REVIEWER` and the `gh` CLI with the static PAT remain available; the token-based `GITHUB` server is disabled as the rollback entry, MADR-0037). **Timeout handling:** the binary waits up to five minutes for the login while the OpenCode client timeout stays one minute (PO decision D6) — the call can fail at the client timeout while the login is still pending server-side. After a first call that times out waiting for login, the agent verifies with a fresh read before any retry, because the write may already have happened (rule in all five OAuth-enabled specs and the scrum-board skill).

**Trust boundary and residuals:** the callback listener binds loopback on a random port for at most the 5-minute auth timeout; `state` is random and validated, and PKCE binds the code to the process verifier. The client secret embedded in the official binary is public — PKCE is the binding control. The authorization link or code received in a tool response is never copied into the conversation, an issue, a comment, a pull request, or evidence (rule in all five OAuth-enabled specs). Because `GITHUB_OAUTH` needs no secret to obtain personal access, it would also be reachable from WORK panes through the shared HOME base layer if a WORK profile (or any other second profile merged over the HOME base layer) were installed on a machine that uses the HOME configuration as base layer — widened from 1 to 5 agents, accepted residual (PO D2, MADR-0036), no WORK-side override. Residual R4 is **dormant on the HOME machine, not closed**: the WORK profile was removed there, including its files and its secrets file (Product Owner confirmation, 2026-12-18, #595 and #596; the removal of the WORK secrets file is not a mitigation of R4); the acceptance stands, the controls are unchanged, and R4 becomes active again if a second profile is installed. Removing the empty `GITHUB_PERSONAL_ACCESS_TOKEN` override silently reverts the server to the inherited static PAT; gate 9 is the fail-closed control that pins argv, environment, rule order, the shared tool deny table, resolution, the disabled `GITHUB` rollback entry and the three-entry fixture. Since #592 (MADR-0038) the shared binary is installed automatically from the latest production release; because a new binary can change the OAuth path beyond the configuration pins (residual R5), the Admin guide requires witness checks after the first start of every new version: the consent page shows the expected official application and exactly the scopes `repo,read:org`, the identity is correct, and no token file was written.

### 1.5 Scenario: Odoo 20 MCP staged activation and metadata-only validation (MADR-0040, #619)

**Trigger:** @fpittelo has selected the Odoo internal user and wants to activate the official Odoo 20 MCP slice. `ODOO` is configured **disabled** (`mcp.servers.ODOO`, `disabled: true`) and the mandatory activation order cannot be skipped or reordered:

```mermaid
sequenceDiagram
    participant PO as @fpittelo (operator)
    participant OC as OpenCode HOME (/mcps)
    participant OD as Odoo 20 MCP (<database_url>/mcp)
    participant A as @architect

    PO->>PO: configure disabled - ODOO_DATABASE_URL in mode-600 env file, no real domain in repo
    PO->>OD: verify CIMD/public-client metadata with calls denied (sanitized facts)
    PO->>OD: approve only https://opencode.ai/oauth/opencode/client.json, DCR off, no dynamic client
    PO->>PO: verify internal named user role/company/ACL/record-rule reach + store modes (stat only)
    PO->>PO: verify exact five-tool inventory and wire IDs with invocation denied -> deterministic fixture
    PO->>A: PO/security acceptance of Medium server-instruction residual and slice controls
    PO->>OC: enable ODOO (remove disabled: true) only after every prerequisite passes
    PO->>OC: /mcps interactive sign-in with finite grant expiry (no link/code/token in evidence)
    PO->>A: operator approval for one Get Fields call on res.partner (metadata-only)
    A->>OD: one operator-approved Get Fields on res.partner (metadata-only)
    OD-->>A: schema metadata only (untrusted data, never authority, no business records)
```

**Postconditions:** `ODOO` reports connected only after the ordered prerequisites and PO/security acceptance; the inventory matches the five documented defaults; one redacted operator-approved `Get Fields` call on `res.partner` performed by `@architect` returns only schema metadata — no `Search`, `Read group`, record read/export or write. The canonical validation route is `@architect` on `openrouter/mistralai/mistral-5-flash` (OpenRouter and its selected inference provider process returned metadata under their policies; no fixed-provider/zero-retention/Swiss-residency claim). **Failure modes:** any failed CIMD/OAuth, DCR-required, account/ACL, store-permission, inventory/schema/resource/prompt/instruction/elicitation drift or runtime model override keeps or returns `ODOO` **disabled** and opens `blocker::active`; detection and disablement are operator-enforced (no automatic enforcement claim), and no weaker API-key/DCR/custom-redirect/bridge fallback is used. After any OAuth timeout, fresh status is read (`opencode mcp list` or `/mcps`) before retrying. Revocation is both Odoo → My Preferences → Security key deletion and `opencode mcp logout ODOO`; rollback disables `ODOO` and removes only its new configuration/rules. PO/security acceptance is required before enablement; before any release/tag, the residual must be remediated or `ODOO` must remain disabled. Acceptance alone does not permit release with `ODOO` enabled while the residual is unremediated. Redacted evidence only: no real domain, user, business record, raw session ID, authorization link/code or token ever enters artifacts. Live OAuth/ACL/store/inventory checks are operator-only and never run in CI.

## 2. Deployment View

| Node | Hosts | Infrastructure |
| :--- | :--- | :--- |
| Local workstation (VIDAR, Linux) | OpenCode runtime, agent/skill profile (`~/.config/opencode/`), the HOME profile-scoped secrets file (`.secrets-home.env`, mode 600, MADR-0010 — the only profile-scoped secrets file present; a second profile, if reinstalled, would carry its own), `github-mcp-server` native binary (`~/.local/bin/`, latest production release installed by `install-github-mcp.sh` with checksum verification (no build attestation — accepted residual R8) and pre-activation tool-list check; rollback copy and 0600 record in `~/.local/state/opencode-home/`; weekly narrow systemd user timer; active at the next background-service start — MADR-0038) — also spawns `GITHUB_OAUTH` (OAuth login as `@fpittelo`, in-memory token, no token file, five-agent access with ordered tool denies, MADR-0035/0036) and `GITHUB_CODE_REVIEWER`; the token-based `GITHUB` entry is disabled as the rollback entry (MADR-0037) | Bare metal |
| Podman runtime (local, rootless) — MADR-0024 D1 | MCP server containers: `INTERVALS` (single Coach server on `coach:latest`; the dev/qa toggle retired, #500); harness container fallback (`harness/run.sh`) | Rootless Podman (daemonless, no root-equivalent socket); runtime presence **verified** by `install.sh` (fail-closed — a `command -v` presence check; it does not assert rootless mode or subuid ranges), not provisioned; tokens injected via environment, the single Coach image pre-pulled at install time (`--policy=missing`) and pulled at run time with `--pull=missing` (MADR-0024 D2). **State after #417/#418:** `install.sh` requires and pre-pulls through `podman`, the `INTERVALS_*` MCP command spawns `podman` (#417), and `harness/run.sh` resolves its container fallback from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418), with the rootless-correct `--userns=keep-id` non-root bound in place of `--user 1000:1000`. CI workflows and `harness/docker/**` images stay Docker-based |
| GitHub Actions runners (ubuntu-latest) | CI pipeline jobs (JSONC validation, Gitleaks via Docker) | GitHub-hosted |
| OpenRouter SaaS | LLM inference + `OPENROUTER` remote MCP endpoint | Public HTTPS, OAuth |
| Intervals.icu SaaS | Training analytics backend for Coach MCP | HTTPS API |

**Installation flow:** `install.sh` symlinks profile files from the repo checkout (`SCRIPT_DIR`-relative, path-independent since #68) into `~/.config/opencode/`, provisions `profiles.sh` with the per-pane `oc-home()` wrapper, and migrates secrets to the profile-scoped file. It calls the narrow `install-github-mcp.sh` (latest production release; checksum verification against the release checksums file — no build attestation, accepted residual R8; isolated tool-list check against the committed inventory; atomic activation with rollback copy and 0600 record) and installs the weekly narrow systemd user timer that runs only that installer (`Persistent=true`, no credential/profile/config/restart). Secrets are sourced per-pane inside the wrapper subshell; the systemd user environment is retired and verified secret-free post-install (see `03-cross-cutting-and-security.md` §1.3, MADR-0010).

**Infrastructure-as-code:** none for this repo itself (it is configuration, not deployed infrastructure). Cloud workloads are governed in separate `iaac-*` repositories (OpenTofu, per `opentofu-iac` skill).
