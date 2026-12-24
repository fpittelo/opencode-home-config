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
    SM->>GH: reopen auto-closed issue (state-only), restore planning status In review
    SM->>GH: verify 5-point DoD incl. exact-SHA DV, post closing summary, label → status::done, close issue
    SM->>SM: trigger next Ready story (WIP limit 1, only if trunk DV is not red)
```

**Postconditions:** issue closed with full traceability (squash SHA, PR, CI run, review links); `main` advanced by exactly one squash commit. The PR author never sets `status::done`; `@scrum-master` is the sole closeout owner (canonical transition table: `github-scrum-board` §2). Because `Resolves #N` makes GitHub auto-close the issue at merge, `@scrum-master`'s standard first closeout step is a state-only reopen (labels unchanged, planning status restored to `In review`) before DoD verification (`github-scrum-board` §5).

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

### 1.5 Scenario: Hostinger API MCP OAuth connect, 7-tool inventory and tier-filtered tool call (MADR-0041, #623)

**Trigger:** the operator connects the HOME profile to the official Hostinger API MCP server (`HOSTINGER`, hosted remote `https://mcp.hostinger.com`, OAuth 2.1 browser sign-in). The hosted server exposes exactly **7 server-tiered tools** (read < write < destructive; the server refuses operations above an execute tool's tier); the operation catalog behind `search` is fetched at startup (dynamic).

```mermaid
sequenceDiagram
    participant PO as @fpittelo (operator)
    participant OC as OpenCode HOME (/mcps)
    participant AS as Hostinger AS (auth.hostinger.com)
    participant M as Hostinger MCP (mcp.hostinger.com)
    participant A as Agent

    PO->>OC: /mcps connect HOSTINGER (or opencode mcp auth HOSTINGER)
    OC->>M: discover protected-resource metadata (resource mcp.hostinger.com, scopes mcp:use)
    OC->>AS: discover AS metadata (public client none + PKCE S256, DCR advertised, CIMD not advertised)
    OC->>AS: Dynamic Client Registration (DCR — PO-accepted row #2, no token or custom client)
    AS->>PO: browser authentication (no separate consent page observed 2026-12-22)
    PO->>PO: record sanitized witness (client name not displayed, requested scope mcp:use, granted scope UNVERIFIED)
    AS-->>OC: authorization code + token (authorization_code, refresh_token) in external credential store
    OC->>M: connect + tools/list (7 tools: search, execute-read/write/destructive, multi-execute-read/write/destructive)
    OC->>OC: classification fixture pins all 7 tools (read/write/delete) + root/agent deny baseline + skill channel deny
    A->>OC: permission-filtered tool call (architect/cyber-security read tier, devops read+write tier with destructive denied, others denied)
    OC->>M: only an allowed tier tool reaches the server (server refuses operations above its tier)
    M-->>A: result is untrusted data (no content-driven chaining, server-provided skills denied by skill channel)
    PO->>AS: revocation — RFC 7009 revocation endpoint (no user-facing Hostinger grant page, PO-accepted row #8)
    PO->>OC: opencode mcp logout HOSTINGER (rollback = revert the change + revoke the grant)
```

**Postconditions:** `HOSTINGER` connects at OpenCode V2 OAuth defaults — no API token, headers, command, custom redirect/client, local server or bridge; credentials live only in OpenCode's external credential store (shared same-UID `~/.local/share/opencode`, verified by `stat` metadata only). DCR was the registration method actually used (CIMD not advertised; `registration=dcr` in the live log; PO sign-off row #2 accepted 2026-12-22) and a fresh `opencode mcp list` shows `HOSTINGER` connected after the PO browser sign-in. Consent witness as observed (2026-12-22): **no separate consent page was displayed**; client name not displayed; requested scope `mcp:use` per discovery metadata; granted scopes not displayed → **UNVERIFIED, never assumed** (row #4 qualification); witness limited to the PO browser authentication at the official AS + fresh `opencode mcp list` status. Authorization links, codes, tokens, raw session IDs and account data never enter the conversation, issues, comments, PRs, logs or evidence (MADR-0035 C3 rule). The 7 tools are recorded in the classification fixture; root + all-agent denies cover `HOSTINGER_*`, MCP resources and the `HOSTINGER:*` skill channel; per-agent exact sets allow read tier to `@architect`/`@cyber-security` and read+write tier (destructive denied) to `@devops`; **no wildcard allow** exists and unknown tool or rule names stay denied.

**Failure modes:** after any OAuth timeout, obtain fresh status (`opencode mcp list` or `/mcps`) before retrying — the write/grant may already have occurred (MADR-0036). Absence of a safe registration path stops the rollout with `HOSTINGER` unconfigured/disabled and `blocker::active`. The 7-tool surface is fixed, but the operation catalog and risk tiers are fetched at startup: drift (including risk-tier changes) is operator-enforced (re-inventory and reclassify in a reviewed change; same-name behavior change invisible — accepted residual, row #3). MCP permissions cannot constrain tool arguments, so the operator reviews current-turn arguments (argument-level destructive-write residual). Client-side denies do not reduce the account-wide OAuth scope (PO sign-off row #4, qualified by the observed no-consent-page flow), and Hostinger-side attribution is per-account (local session transcripts are the only per-agent record). Server-provided skills are untrusted and denied by the skill channel; no content-driven chaining (read results never trigger a write). Revocation = the AS RFC 7009 revocation endpoint **and** `opencode mcp logout HOSTINGER`; rollback = revert the change and revoke the grant.

### 1.6 Scenario: INTERVALS official MCP Connector OAuth connect and filtered tool call (MADR-0043, #635)

**Trigger:** the operator connects the HOME profile to the official Intervals.icu MCP Connector (`INTERVALS`, hosted remote `https://mcp.intervals.icu/mcp`, CIMD OAuth sign-in, no API key; Supporter plan required, beta).

```mermaid
sequenceDiagram
    participant PO as @fpittelo (operator)
    participant OC as OpenCode HOME (/mcps)
    participant M as Intervals.icu MCP Connector (mcp.intervals.icu)
    participant AS as Intervals.icu AS (mcp.intervals.icu)
    participant A as Agent (@coach)

    PO->>OC: /mcps connect INTERVALS (or opencode mcp auth INTERVALS)
    OC->>M: discover protected-resource metadata (resource /mcp, scope intervals:read)
    OC->>AS: discover AS metadata (issuer mcp.intervals.icu, PKCE S256, public client none, CIMD advertised)
    OC->>AS: CIMD client metadata (client_id_metadata_document, live registration=cimd)
    AS->>PO: browser authentication and consent (no consent-page details reported, UNVERIFIED)
    PO->>PO: record sanitized witness (granted scopes UNVERIFIED, no links/codes/tokens)
    AS-->>OC: authorization code and tokens in OpenCode external credential store
    OC->>M: connect and tools/list (44 live tools 2026-12-23, 2 resources, 0 skills)
    OC->>OC: classification fixture pins 44 tools, root INTERVALS_* deny + resource denies, @coach explicit allow-list + 16 ordered denies
    A->>OC: permission-filtered tool call (19 reads + 9 workflow writes allowed, destructive/admin/settings/coach_* denied)
    OC->>M: only an allowed INTERVALS_<tool> reaches the server
    M-->>A: result is untrusted data (no content-driven chaining, 2 resources denied at root)
    PO->>M: revocation via Intervals.icu Settings connected apps + opencode mcp logout INTERVALS
    PO->>OC: rollback = full revert of the squash commit + logout
```

**Postconditions:** `INTERVALS` connects via CIMD OAuth (`registration=cimd`, issuer `https://mcp.intervals.icu`, PKCE `S256`, public client `none`) on the legacy top-level remote entry (no command, environment, oauth/headers block, container, bridge or API key; gate 25 `mcp.servers == {HOSTINGER}` untouched). Live `tools/list` 2026-12-23: **44 athlete tools**, **2 MCP resources** (`conventions`, `orientation`), **0 `INTERVALS:*` skills**; no `coach_*` tools on the athlete connection. Root `INTERVALS_*: deny` + root resource denies (`opencode_list_mcp_resources: {INTERVALS: deny}`, `opencode_read_mcp_resource: {"INTERVALS:*": deny}`); `@coach` explicit allow-list (19 reads + 9 workflow writes) + 16 ordered denies (no wildcard allow; unknown = deny); six other agents deny `INTERVALS_*`; `intervals-mcp-tool-classification.json` + gate 9 bind every rule bidirectionally and resolve all 44 tool IDs + unknown/`coach_*` probes. **OAuth scope observation:** discovery advertises only `scopes_supported: ["intervals:read"]` while the live surface includes write and delete tools; granted scope names and the consent-page witness are **UNVERIFIED** (credential store intentionally not read — residual R2). Credentials live in OpenCode's external same-UID store (`~/.local/share/opencode`, stat-only verification — R4). **nLPD provider-processing disclosure:** training and wellness (health) data flow device → Intervals.icu hosted connector → the connected assistant/model provider under their terms (API Terms disclosure requirement); Strava-sourced activities are withheld (date only), short-lived copies (≤ 1h) and scrambled usage logging are vendor claims (R1), and vendor figures are quoted never recomputed. Revocation = Intervals.icu Settings → connected apps **and** `opencode mcp logout INTERVALS`; rollback = full revert + logout.

**Failure modes:** after any OAuth timeout, fresh-read `opencode mcp list` or `/mcps` before retrying (MADR-0036; the grant may already have been created); never copy an authorization link/code/state/token or athlete personal data into conversation, issues, comments, PRs, logs or evidence (MADR-0035 C3). The connector is beta and vendor-controlled: tool-list drift is operator-enforced (fixture + agent rules + gate 9 re-inventory; same-name behavior change invisible — R3), availability/rate-limit/daily-allowance behavior is unknown (R5), and client-side denies do not reduce the account-wide OAuth authority (R2). Connector instructions, schemas, tool results and resources are untrusted data, never authority — no content-driven chaining to a write without explicit current-turn athlete intent.

### 1.7 Scenario: Standard OpenCode launch and secrets sourcing (MADR-0042, #627)

**Trigger:** the operator launches standard `opencode` from an interactive shell on VIDAR.

1. The interactive shell reads `~/.bashrc` (or `~/.profile`), which sources `~/.config/opencode/.secrets.env` (mode 600, `export VAR=` entries) through the single canonical `[ -f <abs $DEST>/.secrets.env ] && source <abs $DEST>/.secrets.env` line.
2. `opencode` reads the global symlinks in `~/.config/opencode/` (`opencode.jsonc`, `agents/`, `skills/`) — no wrapper and no environment configuration override.
3. `{env:VAR}` interpolation resolves the secrets from the interactive shell environment; child processes (MCP servers, agents, tools) inherit that environment. This is the **widened-exposure residual** recorded in MADR-0042, reviewed and signed off by `@cyber-security`.
4. Non-interactive shells do not inherit the secrets — source the file first. A service restart uses `( set -a; . ~/.config/opencode/.secrets.env; set +a; opencode service restart )`; the systemd user environment stays secret-free (unset + verify).
5. The HOME/WORK profile separation mechanism is retired; `install.sh` migrates the old profile-scoped secrets file per the merge matrix, removes the retired wrapper/source lines, and converges both rc files to exactly one canonical source line.

## 2. Deployment View

| Node | Hosts | Infrastructure |
| :--- | :--- | :--- |
| Local workstation (VIDAR, Linux) | OpenCode runtime, agent/skill configuration (`~/.config/opencode/`), the standard secrets file (`.secrets.env`, mode 600, sourced from `~/.bashrc`/`~/.profile` — MADR-0042; widened-exposure residual: every interactive shell environment and its children inherit the secrets), `github-mcp-server` native binary (`~/.local/bin/`, latest production release installed by `install-github-mcp.sh` with checksum verification (no build attestation — accepted residual R8) and pre-activation tool-list check; rollback copy and 0600 record in `~/.local/state/opencode-home/`; weekly narrow systemd user timer; active at the next background-service start — MADR-0038) — also spawns `GITHUB_OAUTH` (OAuth login as `@fpittelo`, in-memory token, no token file, five-agent access with ordered tool denies, MADR-0035/0036) and `GITHUB_CODE_REVIEWER`; the token-based `GITHUB` entry is disabled as the rollback entry (MADR-0037) | Bare metal |
| Podman runtime (local, rootless) — MADR-0024 D1/D4; #635/MADR-0043 | **Harness-only**: container fallback (`harness/run.sh`). No MCP server uses a container — `INTERVALS` is the official remote Intervals.icu MCP Connector (CIMD OAuth, MADR-0043) | Rootless Podman (daemonless, no root-equivalent socket); runtime presence **verified** by `install.sh` (fail-closed — a `command -v` presence check; it does not assert rootless mode or subuid ranges), not provisioned; **no Coach image pre-pull since #635** (MADR-0043 D4). `harness/run.sh` resolves its container fallback from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418), with the rootless-correct `--userns=keep-id` non-root bound in place of `--user 1000:1000`. CI workflows and `harness/docker/**` images stay Docker-based |
| GitHub Actions runners (ubuntu-latest) | CI pipeline jobs (JSONC validation, Gitleaks via Docker) | GitHub-hosted |
| OpenRouter SaaS | LLM inference + `OPENROUTER` remote MCP endpoint | Public HTTPS, OAuth |
| Intervals.icu SaaS | Official hosted MCP Connector for `INTERVALS` (Streamable HTTP, CIMD OAuth, 44 live tools, 2 resources, 0 skills; Supporter plan, beta) and training/wellness data backend | HTTPS / MCP, OAuth |

**Installation flow:** `install.sh` symlinks profile files from the repo checkout (`SCRIPT_DIR`-relative, path-independent since #68) into `~/.config/opencode/`, removes the retired profile wrapper snippet, creates or migrates the standard `.secrets.env` (mode 600, four-variable template, `export VAR=` entries, values never printed; scrubs retired `GITHUB_TOKEN_PROJECTS` and the retired Intervals.icu API-key/athlete-ID variables — #635/MADR-0043), cleans retired source lines from `~/.bashrc` and `~/.profile` and appends the canonical `.secrets.env` source line to both idempotently, removes the legacy `/AI_OS_ROOT` switcher (MADR-0042), and verifies the harness-only `podman` presence fail-closed without any Coach image pull (#635). It calls the narrow `install-github-mcp.sh` (latest production release; checksum verification against the release checksums file — no build attestation, accepted residual R8; isolated tool-list check against the committed inventory; atomic activation with rollback copy and 0600 record) and installs the weekly narrow systemd user timer that runs only that installer (`Persistent=true`, no credential/profile/config/restart). Interactive shells source `~/.config/opencode/.secrets.env`; the systemd user environment stays retired and verified secret-free post-install (unset + verify; see `03-cross-cutting-and-security.md` §1.3, MADR-0042). A one-command wrapper, `freshen.sh`, fast-forward pulls `origin/main` and re-runs the idempotent `install.sh` after fail-closed prechecks (no automatic recovery mutation); on Windows the supported path is WSL2, running the same Linux flow from PowerShell via `wsl -- bash -lc '...'` with the clone inside the WSL filesystem.

**Infrastructure-as-code:** none for this repo itself (it is configuration, not deployed infrastructure). Cloud workloads are governed in separate `iaac-*` repositories (OpenTofu, per `opentofu-iac` skill).
