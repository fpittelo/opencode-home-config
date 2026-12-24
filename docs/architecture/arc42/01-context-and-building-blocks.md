# Context & Building Blocks

*Status: consolidated from arc42 §1–§5 (seeded Sprint 03, STORY-02 #59; 3-view consolidation #342).*

## 1. Introduction & Goals

### 1.1 Requirements Overview

The **HOME OpenCode profile** is the agent runtime configuration that turns OpenCode into a governed, autonomous software-delivery team for the personal ecosystem of **Frederic Pitteloud (@fpittelo)**. It must:

- Provide **seven specialized agents** (architect, scrum-master, developer, code-reviewer, devops, cyber-security, coach) with precise mandates, model assignments, and permission boundaries.
- Integrate **MCP servers** (GitHub OAuth, GitHub Code Reviewer, disabled GitHub rollback entry, `INTERVALS`, `BROWSER`, `OPENROUTER`, `HOSTINGER`) so agents operate on real platforms with real credentials — without ever handling secrets in plaintext.
- Enforce **deterministic, auditable SCRUM delivery** anchored to GitHub Issues, status labels, and sprint marker issues (board-as-SSOT, MADR-0013).
- Keep personal HOME work separate from professional work: the HOME/WORK profile separation mechanism is retired (MADR-0042) and the HOME configuration runs by standard `opencode` launch with `~/.config/opencode/.secrets.env` sourced from the shell rc files; the WORK profile was removed from the HOME machine (#595/#596); MADR-0034 records the narrow provider-only exception for four explicitly selected EPFL AI models.

### 1.2 Quality Goals

| Goal | Why it matters |
| :--- | :--- |
| Deterministic agent collaboration | Autonomous sprint delivery must not require human intervention except at release gates. |
| Auditability | Every delivery decision is traceable on the GitHub board (issue → PR → review → merge). |
| Security & privacy | Swiss nLPD compliance; zero secrets in repo; segregation of duties for reviews. |
| Zero-warning quality | Every merge passes CI with 0 warnings / 0 failures. |

### 1.3 Stakeholders & Their Goals

| Stakeholder | Goal |
| :--- | :--- |
| @fpittelo (Product Owner) | Governed autonomy: the squad delivers sprints autonomously; he approves only releases (tag `vX.Y.Z` on `main` — MADR-0017). |
| HOME SCRUM agents | Clear mandates, tool access scoped to their role, no permission leakage. |
| @devfpittelo (machine account) | Independent review identity enabling segregation of duties. |

## 2. Architecture Constraints

*SSOT: `home-governance` skill.*

| Constraint | Source | Impact |
| :--- | :--- | :--- |
| Single persistent trunk `main`; feature branches only merge into `main` (MADR-0017) | `home-governance` Rule 1–3 | All delivery automation is shaped around this lifecycle. |
| Zero-tolerance quality gate: CI with 0 warnings / 0 failures on every merge | `home-governance` Rule 4 | CI pipeline (JSONC validation + Gitleaks) is a merge precondition. |
| One explicit @fpittelo approval per release gates tagging `vX.Y.Z` on `main` (MADR-0017) | `home-governance` Rule 5 (normative) | Autonomous loop stops at merged PRs; releases are human-gated. |
| Swiss nLPD / FADP data protection; personal data local & encrypted | `home-governance` §2 | No personal data in config/docs; secrets via `{env:VAR}` interpolation only. |
| Board-as-SSOT: GitHub Issues + status labels + sprint marker issues (no file-based backlogs, no Projects v2; milestones historical only — MADR-0013) | Epic 3 (#57) refinement; MADR-0013 | SCRUM state machine maps onto the label taxonomy. |
| Segregation of duties: reviews by machine account `@devfpittelo` via `GITHUB_CODE_REVIEWER_*` MCP only | #52/#53, enforced by #68 | Permission patterns deny cross-access in both directions. |
| Technology stack: Python ≥ 3.12 (FastMCP/Pydantic v2) for MCP tooling; Rust stable for control planes | `home-governance` §3 | Harness images and future MCP servers follow these standards. |
| Language policy: software deliverables in English; personal topics in French | `home-governance` §2 | All config, docs, PRs, issues in English. |

## 3. System Context & Scope

### 3.1 Business Context

```mermaid
C4Context
    title System Context — HOME OpenCode Profile

    Person(fpittelo, "@fpittelo", "Product Owner — approves releases, owns the ecosystem")
    Person_Ext(devfpittelo, "@devfpittelo", "Machine account — independent review identity")

    System(homeprofile, "HOME OpenCode Profile", "Agent runtime configuration: 7 agents, skills, MCP integrations, CI gates")

    System_Ext(github, "GitHub", "Issues, PRs, branches, Actions CI, releases")
    System_Ext(openrouter, "OpenRouter", "Default LLM provider — model routing & MCP catalog")
    System_Ext(epfl_ai, "EPFL AI (RCP)", "Optional on-prem shared multi-tenant LLM inference — four models")
    System_Ext(intervals, "Intervals.icu", "Athletic training analytics — official MCP Connector (CIMD OAuth, MADR-0043)")
    System_Ext(hostinger, "Hostinger", "Official Hostinger API MCP — hosted remote endpoint with OAuth 2.1 (HOSTINGER; MADR-0041)")
    System_Ext(gitlab, "EPFL GitLab", "Professional work-config counterpart (isolation boundary)")

    Rel(fpittelo, homeprofile, "Owns, configures, approves releases")
    Rel(homeprofile, github, "SCRUM board, branches, PRs, CI via", "GitHub MCP / REST")
    Rel(homeprofile, openrouter, "Default LLM inference & model catalog via", "HTTPS / MCP")
    Rel(homeprofile, epfl_ai, "Deliberately selected HOME inference via", "OpenAI-compatible HTTPS")
    Rel(homeprofile, intervals, "Training and wellness data via official MCP Connector (CIMD OAuth, MADR-0043)", "HTTPS / MCP")
    Rel(homeprofile, hostinger, "Hosting, domains, DNS, VPS and billing MCP via OAuth 2.1 (HOSTINGER, MADR-0041)", "HTTPS / MCP")
    Rel(devfpittelo, github, "Formal PR reviews via", "GITHUB_CODE_REVIEWER MCP")
    Rel(gitlab, homeprofile, "Historical isolation boundary — WORK profile removed; separation retired (MADR-0042)", "Config isolation")
```

**Narrative:** the profile is operated by @fpittelo. Agents act on GitHub (delivery backbone) and OpenRouter (default LLM routing) under scoped permissions. MADR-0034 adds four deliberately selected EPFL RCP models; under the PO's explicit risk acceptance, any HOME content included in such a request may be sent to EPFL infrastructure, while WORK/professional content remains excluded. The Coach MCP connects to Intervals.icu through the official hosted **Intervals.icu MCP Connector** (legacy top-level `mcp.INTERVALS`, `https://mcp.intervals.icu/mcp`, CIMD OAuth with no API key — MADR-0043, #635): 44 live athlete tools (2026-12-23 snapshot; 19 reads + 9 workflow writes allowed to `@coach` by explicit allow-list, 16 destructive/admin/settings/connection/feedback tools denied after the allows, all `coach_*` denied by policy, unknown = deny), 2 MCP resources denied at root, 0 server-provided skills, a committed classification fixture and gate-9 assertions; the connector requires an Intervals.icu Supporter plan and is beta. MADR-0041 adds the official Hostinger API MCP as an enabled hosted remote endpoint (`mcp.servers.HOSTINGER`) with OAuth 2.1 browser sign-in (DCR registration, scope `mcp:use`, no API token): the hosted server exposes exactly 7 server-tiered MCP tools (read < write < destructive; the documented 372 product-area operations dispatch through the execute tools and the operation catalog behind `search` is fetched at startup), root + all-agent denies cover `HOSTINGER_*` + MCP resources + the `HOSTINGER:*` skill channel, and the per-agent tier rules grant read tier to `@architect`/`@cyber-security`/`@devops` and read+write (no delete) to `@devops` only. The EPFL GitLab relationship remains an *isolation* relationship: the work profile must never read or merge HOME data. The HOME/WORK profile separation mechanism is retired (MADR-0042) and only the HOME profile is installed on the HOME machine (#595/#596); the standard `opencode` launch reads the `~/.config/opencode/` symlinks with `~/.config/opencode/.secrets.env` sourced from `~/.bashrc`/`~/.profile`. WORK already defines `epfl-ai` independently, so provider overlap through the global base is intentional rather than exclusive HOME visibility.

### 3.2 Technical Context

| Channel | Protocol | Notes |
| :--- | :--- | :--- |
| GitHub MCP servers (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`; disabled `GITHUB` rollback entry) | stdio → shared native binary (latest production release auto-installed by `install-github-mcp.sh`: checksum verified against the release checksums file, no build attestation — accepted residual R8, pre-activation tool-list check against the committed inventory, atomic activation with rollback copy and 0600 local record; weekly narrow systemd user timer — MADR-0038/#592) | Two enabled servers: `GITHUB_OAUTH` uses interactive OAuth login as `@fpittelo` with an in-memory token (`--oauth-scopes=repo,read:org`, no token configured; five-agent access with ordered tool denies driven by the committed classification table, MADR-0035/0036/0038), and `GITHUB_CODE_REVIEWER` authenticates as `@devfpittelo` (SoD split per #68; 29 advertised tools after 16 excludes). `GITHUB` is present with `enabled: false` as the gate-pinned rollback entry (PAT environment unchanged; MADR-0037, #581). The security-alert server is retired — dormant at retirement (no alert sources enabled; audit 2026-12-08) and re-provisionable only through a separate decision (MADR-0037). CI triage re-homed on the Ubuntu-managed `gh` CLI; Projects v2 board retired — MADR-0022 (#400/#401). |
| Coach MCP server (`INTERVALS`, MADR-0043 #635) | remote streamable-HTTP, legacy top-level `mcp.INTERVALS` (`https://mcp.intervals.icu/mcp`, `type: remote`, `enabled: true`, no command/environment/oauth/headers, no API key) | Official Intervals.icu MCP Connector; CIMD OAuth (issuer `https://mcp.intervals.icu`, PKCE `S256`, public client `none`; live registration `registration=cimd`), Supporter plan required, beta. Live `tools/list` 2026-12-23: **44 athlete tools** (no `coach_*` on the athlete connection), **2 MCP resources** (`conventions`, `orientation`), **0 `INTERVALS:*` skills**. Root `INTERVALS_*: deny` + root resource denies (`opencode_list_mcp_resources: {INTERVALS: deny}`, `opencode_read_mcp_resource: {"INTERVALS:*": deny}`); `@coach` explicit allow-list (19 reads + 9 workflow writes) + 16 ordered denies, no wildcard allow, six other agents deny; classification fixture `intervals-mcp-tool-classification.json` + gate 9 bidirectional binding/probes. Discovery advertises only `intervals:read`, granted scopes and consent witness UNVERIFIED (MADR-0043 R2); Strava-sourced activities withheld (date only); beta vendor drift operator-enforced (R3); credentials in OpenCode's external same-UID store (R4). Revocation = Intervals.icu Settings → connected apps + `opencode mcp logout INTERVALS`; rollback = full revert. |
| Playwright browser MCP (`BROWSER`, MADR-0009 #207) | stdio → npx `@playwright/mcp` (pinned 0.0.83; pin-time registry audit by `install.sh` — npx re-resolves per session) | Ephemeral-profile browser automation for user-journey verification against coach-web dev/qa lanes; loopback-origin allowlist; @developer/@devops only. |
| OpenRouter MCP (`OPENROUTER`) | remote streamable-HTTP | OAuth handled by OpenCode on first use; no stored token. |
| Hostinger API MCP (`HOSTINGER`, MADR-0041 #623) | remote streamable-HTTP, V2 `mcp.servers.HOSTINGER` | Official hosted endpoint `https://mcp.hostinger.com`; `codemode: false`, `pool: false`, finite pinned timeout (`startup`/`catalog` 30000 ms, `execution` 60000 ms); OAuth 2.1 at V2 defaults (no token, headers, command or custom client). Authorization metadata verified 2026-12-22: resource `https://mcp.hostinger.com`, AS `https://auth.hostinger.com`, public client `none` + PKCE S256, scope `mcp:use`, DCR only (CIMD not advertised; live log `registration=dcr` — PO-accepted, MADR-0041 row #2); consent observed 2026-12-22: no separate consent page displayed, granted scope UNVERIFIED. Exactly **7 server-tiered MCP tools** (`search`, `execute-read`/`write`/`destructive`, `multi-execute-read`/`write`/`destructive`; server-enforced risk tiers; 372 operations behind the execute tools; `search` operation catalog dynamic). Root + all-agent `HOSTINGER_*: deny` + MCP resource denies + `skill` namespace deny for `HOSTINGER:*` (18 server-provided skills); per-agent tier rules (read tier for architect/cyber-security/devops; read+write, delete denied for devops; others denied); 7-tool fixture + gate 25 checker. Revocation via AS RFC 7009 revocation endpoint + `opencode mcp logout HOSTINGER` (no user-facing Hostinger grant page — PO-accepted row #8). |
| LLM inference | HTTPS (OpenRouter API; optional OpenAI-compatible EPFL RCP API) | Defaults and every agent assignment remain `openrouter/<model>`; four `epfl-ai/<model>` entries require deliberate selection and `EPFL_AI_API_KEY` (MADR-0034). |
| Herdr agent runtime (MADR-0005, #148) | Unix socket `~/.config/herdr/herdr.sock` + real PTY panes | Technology Layer node on VIDAR — hosts OpenCode TUI panes, reports agent lifecycle (working/blocked/idle); pinned v0.9.5 binary installed by `install.sh`; strictly local (no SSH remote). |
| CI | GitHub Actions | JSONC validation + diff-scoped Gitleaks scan per PR (pinned gitleaks-action v3.0.0); full-history scan runs in the scheduled deep-validation workflow (MADR-0003). |

### 3.3 Scope Decisions

- **In scope:** agent definitions, permission model, provider wiring (OpenRouter plus the four-model EPFL exception in MADR-0034), MCP server wiring (the official hosted `INTERVALS` connector with its 44-tool explicit `@coach` allow-list/ordered denies, classification fixture and gate-9 assertions — MADR-0043 #635; the hosted remote `HOSTINGER` entry with its 7-tool tiered permission policy, skill-channel deny, fixture and static checker — MADR-0041 #623), skills library, install script, CI pipeline, SCRUM board automation, architecture documentation, Herdr agent-runtime integration (pinned binary install + documented integration-file lifecycle, MADR-0005).
- **Out of scope:** the OpenCode runtime itself (upstream product), MCP server implementations (separate repos, e.g. coach), any local/community Intervals.icu MCP wrapper, bridge, proxy, dual server or API-key fallback (MADR-0043), Hostinger API-token auth (`HOSTINGER_API_TOKEN`), the local `npx @hostinger/mcp` server/per-product binaries and the other Hostinger MCP services (MADR-0041), EPFL work configuration (`opencode-work-config`), cloud infrastructure repos (`iaac-*`), Herdr's own internals (upstream product — this repo pins and installs the binary; it does not track Herdr-owned integration files).

## 4. Solution Strategy

The architecture follows four strategic pillars:

1. **Agent-spec-driven configuration.** Every agent is a Markdown file (`agents/<name>.md`) with YAML frontmatter (model, temperature, permission rules) and a prompt body defining its mandate. The configuration is data, not code — reviewable, diffable, and CI-validated.

2. **Skills as knowledge modules.** Domain knowledge (governance, SCRUM board operations, diagramming, IaC, TDD, …) lives in `skills/<name>/SKILL.md` and is activated contextually. This keeps agent prompts lean and knowledge versioned. CI enforces the skill inventory.

3. **MCP as the only integration layer.** Agents never touch platforms directly; all platform access (GitHub, Intervals.icu, OpenRouter) flows through scoped MCP servers with explicit per-agent permission patterns (allow/deny, last-match-wins). Secrets are provisioned via `{env:VAR}` interpolation from `~/.config/opencode/.secrets.env` (mode 600, `export VAR=` entries) sourced from `~/.bashrc`/`~/.profile`; the standard `opencode` launch reads the global symlinks and inherits the interactive shell environment. Non-interactive shells do not inherit the secrets (source the file first; explicit sourced service restart). No systemd import; the widened-exposure residual is recorded in MADR-0042 and requires explicit `@cyber-security` sign-off. Profile separation is retired (MADR-0042); secrets are never stored in the repo.

4. **Board-as-SSOT delivery.** The SCRUM process is encoded in agent specs (`github-scrum-board` skill + #58 state machine) and executed against GitHub Issues/status labels/sprint marker issues (MADR-0013). The autonomous loop delivers into `main` (the trunk — MADR-0017); humans gate releases.

Key decisions are indexed in `docs/adr/README.md` (single MADR index — see `03-cross-cutting-and-security.md` §5; wired by STORY-03 #60).

## 5. Building Block View

### 5.1 Whitebox Overall System

```mermaid
C4Container
    title Container Diagram — HOME OpenCode Profile

    Person(fpittelo, "@fpittelo", "Product Owner")
    System_Ext(github, "GitHub", "Issues, PRs, CI, releases")
    System_Ext(openrouter_api, "OpenRouter", "Default LLM inference & MCP")
    System_Ext(epfl_ai_api, "EPFL AI (RCP)", "Optional four-model OpenAI-compatible inference")
    System_Ext(intervals, "Intervals.icu", "Training analytics")
    System_Ext(hostinger, "Hostinger", "Official Hostinger API MCP — hosted remote endpoint (HOSTINGER)")

    Container_Boundary(home_profile, "HOME OpenCode Profile (installed to ~/.config/opencode)") {
        Container(opencode_jsonc, "opencode.jsonc", "JSONC", "Provider scoping, default agent + mode gating, MCP server registry, env interpolation")
        Container(agents, "Agent Specs (7)", "Markdown + YAML frontmatter", "Mandates, models, permission rules per agent")
        Container(skills, "Skills (16)", "Markdown", "Governance, SCRUM board, arc42, mermaid, IaC, TDD, ...")
        Container(installer, "install.sh + install-github-mcp.sh", "Bash", "Path-independent symlinking into ~/.config/opencode; latest-release github-mcp-server installer and weekly narrow user timer (MADR-0038)")
        Container(ci, "CI Pipeline", "GitHub Actions", "JSONC validation, agent/skill presence, diff-scoped Gitleaks scan")
        Container(arc42docs, "arc42 Docs", "Markdown", "Architecture documentation (this tree)")
    }

    Container_Boundary(mcp_servers, "MCP Servers (native binary / remote)") {
        Container(mcp_github, "GITHUB MCP (disabled)", "Native binary process", "Disabled token-based rollback entry, enabled: false (MADR-0037)")
        Container(mcp_reviewer, "GITHUB_CODE_REVIEWER MCP", "Native binary process", "Formal PR reviews as @devfpittelo (SoD) + issue AC reads (#526), formal-review-only 29-tool surface (#528)")
        Container(mcp_github_oauth, "GITHUB_OAUTH MCP", "Native binary process (OAuth login)", "Board/repo operations as the signed-in user; in-memory token, five-agent access with ordered tool denies (MADR-0035/0036); enabled server with the reviewer")
        Container(mcp_coach, "INTERVALS MCP", "Remote streamable-HTTP, legacy mcp.INTERVALS", "Official Intervals.icu MCP Connector — CIMD OAuth, 44 tools, explicit @coach allow-list, 2 resources denied (MADR-0043)")
        Container(mcp_browser, "BROWSER MCP", "npx @playwright/mcp (pinned, stdio)", "Ephemeral-profile browser automation, loopback-origin allowlist (MADR-0009)")
        Container(mcp_openrouter, "OPENROUTER MCP", "Remote streamable-HTTP", "Model catalog & docs lookup, OAuth")
        Container(mcp_hostinger, "HOSTINGER MCP", "Remote streamable-HTTP, V2 mcp.servers.HOSTINGER", "Official Hostinger API MCP, hosted OAuth 2.1 (DCR), 7 server-tiered tools, server-enforced risk tiers, 18 server-provided HOSTINGER:* skills denied by the skill channel (MADR-0041)")
    }

    Container(herdr_runtime, "Herdr Agent Runtime", "Native binary (pinned v0.9.5, SHA256-verified)", "PTY pane host + lifecycle state server (MADR-0005); integration plugins in ~/.config/opencode are untracked and Herdr-owned")

    Rel(fpittelo, agents, "Owns & approves")
    Rel(agents, mcp_reviewer, "Reviews via (code-reviewer only)", "GITHUB_CODE_REVIEWER_*")
    Rel(agents, mcp_github_oauth, "Board/repo operations via (five agents, ordered tool denies)", "GITHUB_OAUTH_*")
    Rel(agents, mcp_coach, "Coaching via (coach only, explicit allow-list + ordered denies)", "INTERVALS_<tool>")
    Rel(agents, mcp_browser, "Journey verification via (developer/devops only)", "BROWSER_* tools")
    Rel(agents, mcp_openrouter, "Model catalog via", "OPENROUTER_* tools")
    Rel(agents, mcp_hostinger, "Read tier: architect/cyber-security/devops; read+write (no delete): devops; all others denied (MADR-0041)", "HOSTINGER_* / resource / skill denies")
    Rel(mcp_hostinger, hostinger, "OAuth 2.1 + MCP over HTTPS", "HTTPS / MCP")
    Rel(agents, openrouter_api, "Default LLM inference via", "HTTPS")
    Rel(agents, epfl_ai_api, "Deliberately selected HOME inference via", "OpenAI-compatible HTTPS")
    Rel(mcp_reviewer, github, "Reviews as @devfpittelo", "REST")
    Rel(mcp_github_oauth, github, "OAuth login (loopback callback) + API", "HTTPS / REST")
    Rel(mcp_coach, intervals, "OAuth + MCP (training and wellness data)", "HTTPS / MCP")
    Rel(mcp_openrouter, openrouter_api, "Serves catalog", "MCP over HTTPS")
    Rel(installer, agents, "Symlinks profile files")
    Rel(installer, herdr_runtime, "Installs pinned binary (SHA256-verified)")
    Rel(herdr_runtime, agents, "Hosts OpenCode TUI panes running", "real PTY + Unix socket")
    Rel(ci, opencode_jsonc, "Validates JSONC + secrets")
```

### 5.2 Level 2 — Motivation & Explanation

| Building block | Responsibility | Key interfaces |
| :--- | :--- | :--- |
| `opencode.jsonc` | Single runtime configuration: `enabled_providers: ["openrouter", "epfl-ai"]`, four optional EPFL models via the bundled native provider package (MADR-0034), `default_agent: "architect"` + built-in `build`/`plan` mode disabling (#149), MCP registry, `{env:VAR}` secret interpolation | OpenCode runtime schema (https://opencode.ai/config.json) |
| `agents/*.md` (7) | Role mandates, model assignments, permission boundaries (allow/deny, last-match-wins) | OpenCode agent loading; frontmatter schema |
| `skills/*/SKILL.md` (16) | Versioned domain knowledge activated on demand; `github-scrum-board` §5 carries bounded GitHub read/output discipline (including the `gh issue list` and `gh run` CI-triage recipes) and board-write error guidance | Skill frontmatter (`name`, `description`) |
| `install.sh` + `install-github-mcp.sh` | Path-independent installation (symlinks from `SCRIPT_DIR`) into `~/.config/opencode`; migrates secrets into the standard `.secrets.env` (four-variable template; scrubs retired `GITHUB_TOKEN_PROJECTS` and the retired Intervals.icu API-key/athlete-ID variables, MADR-0043) and wires its canonical rc source line in `~/.bashrc`/`~/.profile`, retires the profile separation mechanism (MADR-0042); verifies the harness-only `podman` presence fail-closed without any Coach image pull (#635/MADR-0043); installs the pinned Herdr binary and delegates `github-mcp-server` to the narrow latest-release installer (checksum verification, isolated tool-list check, atomic activation, rollback copy, 0600 record, weekly systemd user timer; residual R8 — MADR-0038) | Bash (standard `opencode` launch with `.secrets.env` sourced from shell rc, MADR-0042; narrow installer `install-github-mcp.sh`) |
| `.github/workflows/ci.yml` | Zero-warning gate: JSONC validation, agent/skill presence inventory, diff-scoped Gitleaks scan per PR (pinned gitleaks-action v3.0.0); full-history scan runs in the scheduled `deep-validation.yml` (MADR-0003) | GitHub Actions |
| MCP servers | Platform integration with credential isolation; SoD via separate server + machine account; two enabled GitHub servers (`GITHUB_OAUTH`, `GITHUB_CODE_REVIEWER`) plus the disabled `GITHUB` rollback entry (MADR-0037); enabled hosted remote **`INTERVALS` official Intervals.icu MCP Connector** (CIMD OAuth, 44 live tools, explicit `@coach` allow-list + 16 ordered denies, 2 resources denied, 0 skills, classification fixture + gate 9 — MADR-0043); enabled hosted remote `HOSTINGER` with OAuth 2.1, 7 server-tiered tools, skill-channel deny and fixture/checker (MADR-0041) | MCP stdio (native binary / npx) / streamable-HTTP (remote) |
| Herdr runtime (MADR-0005) | Hosts OpenCode TUI panes as real PTYs; reports agent lifecycle (working/blocked/idle); sessions survive detach (`ctrl+b q` → `herdr`) and server restarts | `herdr` CLI (client/server), Unix socket `~/.config/herdr/herdr.sock`, integration plugins in `~/.config/opencode/` (untracked, Herdr-owned) |

**Permission model invariants (enforced since #68, extended by #108, #150):**
- `@code-reviewer`: `GITHUB_*: deny`, `GITHUB_OAUTH_*: deny`, then `GITHUB_CODE_REVIEWER_*: allow` — acts ONLY as `@devfpittelo`. Since #526 the reviewer server carries the `issues` toolset (AC reads before scope assessment). Since #528 (PO Option 1, #563) and #592 (MADR-0038) the whole non-review write surface of the four-toolset server (16 tools, measured from the v2.4.2 binary — `update_issue_status` added in 2.4.1; `get_file_blame` added read-only in 2.4.2) is reduced to the two formal review-write tools (`pull_request_review_write`, `add_comment_to_pending_review`): the 16 ordered tool denies appear **after** the namespace allow (last-match-wins) AND the same 16 names form exactly one set-equal `--exclude-tools` argument on the reviewer command — one gate-9 SSOT constant asserted equal to the committed classification table, a committed tool-name-only inventory covering all three server commands (measured from the v2.4.2 binary; the recorded `mcp_version` is the measurement baseline, not an install pin), and the read-only convergence probe (`harness/probes/verify-reviewer-tool-surface.py`: 29/29 with excludes, 45 advertised → 29 effective without excludes via OpenCode introspection). Gate 9 also pins the toolset set and the `--features`/`--read-only`/`--lockdown-mode` bans (MADR-0022 addenda 2026-12-13 / 2026-12-17). A release that changes the tool list is held back by `install-github-mcp.sh` until a reviewed PR updates the inventory and classification; any `--features` (especially `pull_request_artifacts`), flag change, toolset add/remove or reported tool-list change is a re-enumeration reopen trigger.
- Every agent: `GITHUB_*: deny` — the token-based `GITHUB` server is disabled (`enabled: false`, rollback entry, #581/MADR-0037); no agent file carries a `GITHUB_*: allow` rule and representative `GITHUB_<tool>` IDs resolve to `deny`. All agents except `@code-reviewer`: `GITHUB_CODE_REVIEWER_*: deny` — cannot impersonate the reviewer.
- Global default-deny baseline (#150, #635 MADR-0043): `opencode.jsonc` denies `INTERVALS_*` at the root `permission` level — built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit zero Coach MCP access — and denies `INTERVALS` MCP resources via `opencode_list_mcp_resources: {INTERVALS: deny}` and `opencode_read_mcp_resource: {"INTERVALS:*": deny}` (`INTERVALS` is the official remote Intervals.icu MCP Connector, 44 live tools 2026-12-23; 2 resources, 0 `INTERVALS:*` skills so no `skill` rule).
- `@coach` only: explicit allow-list — 19 reads + 9 workflow writes as `INTERVALS_<tool>: allow`, followed by 16 explicit denies (`INTERVALS_<tool>: deny`, ordered after the allows), **no wildcard allow**; unknown tools stay denied via the root baseline; all `coach_*` tools denied by policy (0 advertised on the athlete connection). `agents/coach.md` is the sole allow agent; the committed 44-tool classification fixture binds every rule bidirectionally and gate 9 resolves all 44 tool IDs + unknown/`coach_*` probes per agent.
- All other agents: `INTERVALS_*: deny` (explicit per-agent backstop of the global baseline); they also restate the INTERVALS MCP resource denies (HOSTINGER precedent).
- `@architect` and `@coach` only: `OPENROUTER_*: allow`; all other agents `OPENROUTER_*: deny` (supersedes #67's "all agents" rule; key case renamed from `openrouter_*` by #510).
- Global default-deny baseline (#207, MADR-0009): `opencode.jsonc` denies `BROWSER_*` at the root `permission` level — built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit zero browser access.
- `@developer` and `@devops` only: `BROWSER_*: allow` — Playwright browser MCP (ephemeral profile, loopback-origin allowlist) for coach-web dev/qa user-journey verification; all other agents `BROWSER_*: deny` (explicit per-agent backstop).
- Retired security-alert namespace (#581, MADR-0037): the `GITHUB_SECURITY` server entry, root rule, agent rules, gate policy/flag pin, fixture entry and identity-probe row are removed; gate 9 asserts absence by prefix in the mcp block, the root permissions and every agent front-matter. The capability is absent until a separate decision (MADR) — which must not re-add the retired server or widen `GITHUB_OAUTH` — with the concrete options and re-open trigger recorded in MADR-0037 and arc42 §3. The `GITHUB_ACTIONS` MCP namespace retired with its server (MADR-0022, #401) — CI triage is re-homed on the Ubuntu-managed `gh` CLI under the bash `permission.bash` deny tail (destructive/bypass set + retired write equivalent root-denied; @devops-only write carve-out; @developer read-only list/view/watch).
- **`GITHUB_OAUTH_*` (five-agent access — MADR-0035, #573; MADR-0036, #576; MADR-0037, #581; MADR-0038, #592; formal-review deny MADR-0039, #646):** one of the **two enabled GitHub MCP servers** (with `GITHUB_CODE_REVIEWER`), on the same shared auto-installed native binary, authenticating by interactive OAuth login instead of a stored token (no token configured, in-memory token only, `--oauth-scopes=repo,read:org`, `environment` holding exactly the defensive empty override `GITHUB_PERSONAL_ACCESS_TOKEN: ""`). The token-based `GITHUB` entry is present with `enabled: false` as the gate-pinned rollback entry (rollback is a full revert of #581); the security-alert server is retired. Root `permission` denies `GITHUB_OAUTH_*`; `architect`, `cyber-security`, `developer`, `devops` and `scrum-master` re-allow it **after** `GITHUB_*: deny` (last-match-wins); `coach` and `code-reviewer` carry an explicit deny. Each allow file carries the ordered per-agent tool deny table (4 / 13 / 16: `create_repository`/`fork_repository` plus the two formal-review tools `add_comment_to_pending_review`/`pull_request_review_write` — denied for all five OAuth agents per MADR-0039, preserving formal reviews exclusively with `@devfpittelo` via `GITHUB_CODE_REVIEWER` — for architect/developer/devops; those plus the pull-request/file writes for scrum-master; plus `issue_write`/`sub_issue_write`/`update_issue_status` for cyber-security) after the allow; the single source for every tool decision is the committed classification table `harness/config-validation/github-mcp-tool-classification.json` (unknown = deny), asserted equal in both directions to the per-agent deny lists and the reviewer exclude set. Gate 9 (`check_coach_exclusivity.py`) enforces the five-agent allow set, the shared deny table bound to the v2.4.2-measured inventory, the classification-table agreement, the rule order of `GITHUB_OAUTH_*` and `GITHUB_CODE_REVIEWER_*` after `GITHUB_*`, the last-match-wins resolution of representative tool IDs over the remaining GitHub namespaces (every `GITHUB_<tool>` denied for every agent), rejects any root `GITHUB_*` wildcard, pins the exact argv (any other flag, including `--oauth-client-id`, `--oauth-client-secret`, `--oauth-callback-port`, `--read-only`, `--toolsets`, `--features`, `--log-file`, `--enable-command-logging`, fails), pins the one-key empty-override environment, asserts the `GITHUB` entry exists with `enabled` exactly `false`, asserts the retired security-namespace absence by prefix, and reads the committed three-entry command/environment fixture (`harness/config-validation/github-mcp-servers.json`: `GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`; a fourth entry fails). Before the OAuth login completes, calls fail with an authentication message and there is no GitHub MCP fallback for board work — `GITHUB_CODE_REVIEWER` and the `gh` CLI with the static PAT remain available. The authorization link or code received in a tool response is never copied into the conversation, an issue, a comment, a pull request, or evidence (rule in all five OAuth-enabled specs, C3/C6); after a first call that times out while waiting for the login, a fresh read precedes any retry (rule in all five specs and the scrum-board skill, C7). Notice the empty override is not fail-closed by itself: removing it silently turns the server back into a static-PAT server; the gate is the fail-closed control (MADR-0035). Rollback of the MADR-0039 formal-review denies reverts the implementation squash commit and then the decision-record squash commit #610 / `e24a9f7` in reverse merge order — an implementation-only revert is not valid while MADR-0039 remains accepted.
- **`HOSTINGER_*` (hosted OAuth MCP — MADR-0041, #623):** the hosted server exposes exactly 7 fixed tools with server-enforced risk tiers (read: `search`, `execute-read`, `multi-execute-read`; write: `execute-write`, `multi-execute-write`; destructive: `execute-destructive`, `multi-execute-destructive`); root `HOSTINGER_*: deny` default-deny baseline plus built-in MCP resource denies (`opencode_list_mcp_resources: {HOSTINGER: deny}`, `opencode_read_mcp_resource: {"HOSTINGER:*": deny}`) and the `skill`-action namespace deny for `HOSTINGER:*` (denies the 18 server-provided skills). All seven committed agents restate those denies. `@architect` and `@cyber-security` allow exactly the read-tier tool IDs; `@devops` allows exactly the read+write-tier tool IDs and explicitly denies the destructive-tier tool IDs ordered after the allows (**every delete action forbidden**); `coach`, `code-reviewer`, `developer`, `scrum-master` have no allows. **No wildcard allow anywhere** — unknown/new tool names stay denied; the operation catalog behind `search` is dynamic. The committed 7-tool classification fixture `harness/config-validation/hostinger-mcp-tool-classification.json` binds every rule name bidirectionally, and gate 25 (`check_hostinger_mcp.py`, Tier B `test_check_hostinger_mcp.py`) pins the entry, fixture, per-agent sets, skill deny and non-executing permission-engine probes. The three Hostinger-visible agent specs carry the untrusted-data + no-chaining rule extended to server-provided skills (catalog entries, descriptions, SKILL.md bodies and supporting files).
- **`GITHUB_ACTIONS_*` and `GITHUB_PROJECTS_*` retired (MADR-0022, #400/#401):** both MCP servers are removed. CI triage is re-homed on the Ubuntu-managed `gh` CLI under the bash tiers gate (Gate 16); the Projects v2 planning namespace, its server, and its `project`-scope PAT are removed. The execution SSOT remains the `status::*` labels + sprint markers (MADR-0013) — no Projects v2 surface exists in the config.
- The namespace-exclusivity invariant (INTERVALS_* @coach-only #150, official remote entry + explicit 44-tool allow-list/ordered denies, root resource denies, classification fixture and retired-secret absence pinned by the same gate as of #635/MADR-0043; BROWSER_* @developer/@devops-only #207; GITHUB_OAUTH_* five-agent access #573/MADR-0035 and #576/MADR-0036 with its ordered tool deny table, argv, environment, rule-order and resolution pins; the classification table as SSOT for the tool decisions #592/MADR-0038; disabled `GITHUB` entry with `enabled: false`, prefix absence of the retired security namespace and no `GITHUB_*: allow` rules #581/MADR-0037; three-entry fixture) is machine-enforced by `harness/config-validation/check_coach_exclusivity.py` (gate 9 of `harness/run-config-gate.sh`, invoked by `ci.yml` as the delegated config gate).
- **Skill-scoping permission invariant (#650, MADR-0044, Gate 27):** root `opencode.jsonc` `permission.skill` carries `"*": deny` first and `"HOSTINGER:*": deny` last, so built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit zero skills; every agent restates `"*": deny` first, its exact pinned allowlist, and `"HOSTINGER:*": deny` last, with zero wildcard allows and zero `INTERVALS` skill keys; allowed skill names resolve either to an on-disk `skills/<name>/SKILL.md` or to the pinned non-repo allowlist (`grilling`, `opencode`, `report`), and unknown/unpinned external skills (e.g. `grill-me`) fail closed; the vendored `openrouter-models`/`openrouter-benchmarks` skills are `@architect`-only, `@coach` allows only `coach` (its dead `home-governance` table row removed), and `herdr` is scoped to `@architect`/`@developer`/`@devops`. The exact per-agent matrix and non-executing last-match-wins probes are machine-enforced by Tier A Gate 27 (`harness/config-validation/check_skill_scoping.py`, Tier B `test_check_skill_scoping.py`).

**Mode gating invariants (enforced since #149):**
- `opencode.jsonc` sets `"default_agent": "architect"` — every OpenCode session launches into the governed Solution Architect persona (`agents/architect.md` declares `mode: primary`).
- Built-in `build` and `plan` modes are disabled (`"agent": { "build": { "disable": true }, "plan": { "disable": true } }`) — the TUI mode switcher offers governed HOME SCRUM agents only.

### 5.3 Level 3

Not required at this stage — the profile is configuration, not layered code. Component-level detail may be added for the harness (`harness/`) if it grows.
