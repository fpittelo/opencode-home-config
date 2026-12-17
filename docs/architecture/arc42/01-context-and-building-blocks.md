# Context & Building Blocks

*Status: consolidated from arc42 §1–§5 (seeded Sprint 03, STORY-02 #59; 3-view consolidation #342).*

## 1. Introduction & Goals

### 1.1 Requirements Overview

The **HOME OpenCode profile** is the agent runtime configuration that turns OpenCode into a governed, autonomous software-delivery team for the personal ecosystem of **Frederic Pitteloud (@fpittelo)**. It must:

- Provide **seven specialized agents** (architect, scrum-master, developer, code-reviewer, devops, cyber-security, coach) with precise mandates, model assignments, and permission boundaries.
- Integrate **MCP servers** (GitHub, GitHub Code Reviewer, Coach, OpenRouter) so agents operate on real platforms with real credentials — without ever handling secrets in plaintext.
- Enforce **deterministic, auditable SCRUM delivery** anchored to GitHub Issues, status labels, and sprint marker issues (board-as-SSOT, MADR-0013).
- Separate HOME agents, MCP servers, data, and secrets from the professional work profile (`opencode-work-config`); MADR-0034 records the narrow provider-only exception for four explicitly selected EPFL AI models.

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
    System_Ext(intervals, "Intervals.icu", "Athletic training analytics (Coach MCP)")
    System_Ext(google, "Google Workspace", "Gmail, Calendar, Drive — the PO's own account, read-only")
    System_Ext(gitlab, "EPFL GitLab", "Professional work-config counterpart (isolation boundary)")

    Rel(fpittelo, homeprofile, "Owns, configures, approves releases")
    Rel(homeprofile, github, "SCRUM board, branches, PRs, CI via", "GitHub MCP / REST")
    Rel(homeprofile, openrouter, "Default LLM inference & model catalog via", "HTTPS / MCP")
    Rel(homeprofile, epfl_ai, "Deliberately selected HOME inference via", "OpenAI-compatible HTTPS")
    Rel(homeprofile, intervals, "Training data via", "Coach MCP (HTTPS)")
    Rel(homeprofile, google, "Explicitly requested Gmail/Calendar/Drive reads via", "Google Workspace MCP (loopback OAuth, HTTPS)")
    Rel(devfpittelo, github, "Formal PR reviews via", "GITHUB_CODE_REVIEWER MCP")
    Rel(gitlab, homeprofile, "Deep-merge shield separates work config from", "Config isolation")
```

**Narrative:** the profile is operated by @fpittelo. Agents act on GitHub (delivery backbone) and OpenRouter (default LLM routing) under scoped permissions. MADR-0034 adds four deliberately selected EPFL RCP models; under the PO's explicit risk acceptance, any HOME content included in such a request may be sent to EPFL infrastructure, while WORK/professional content remains excluded. The Coach MCP connects to Intervals.icu for the athletic domain. MADR-0035 (#539) adds a **read-only** Google Workspace path: only `@architect` may retrieve explicitly requested Gmail/Calendar/Drive content from the PO's own account, and that content becomes part of the local architect transcript processed through OpenRouter — an explicit, disclosed trust boundary rather than a confidentiality claim. The EPFL GitLab relationship remains an *isolation* relationship: the work profile must never read or merge HOME data. WORK already defines `epfl-ai` independently, so provider overlap through the global base is intentional rather than exclusive HOME visibility.

### 3.2 Technical Context

| Channel | Protocol | Notes |
| :--- | :--- | :--- |
| GitHub MCP servers (`GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_SECURITY`) | stdio → native binary (pinned v2.2.0, SHA256-verified by `install.sh`) | Personal-access-token authenticated; SoD split per #68; security-alert triage per MADR-0011 — currently dormant (no alert sources enabled). CI triage re-homed on the pinned `gh` CLI; Projects v2 board retired — MADR-0022 (#400/#401). |
| Coach MCP server (`COACH_MAIN`) | stdio → container (rootless Podman — MADR-0024 D1; `podman run -i --rm --pull=missing`, #417) | Intervals.icu coaching access on the `coach:latest` promotion tag (single server — the dev/qa toggle retired, #500). |
| Google Workspace MCP (`GOOGLE_WORKSPACE`, MADR-0035 #539) | stdio → container (rootless Podman, exact tag+digest `2.10.2@sha256:e245aad8…`; read-only rootfs, keep-id, dropped caps; one loopback publication `127.0.0.1:8765`) | **Read-only** Gmail/Calendar/Drive for `@architect` only: seven read tools, six read-only scopes, one account, client JSON mounted read-only (client ID interpolated only — never the secret). Google content is **untrusted data** and never leaves the architect turn; provider-side processing under standard OpenRouter terms is disclosed in §1.1 and `03` §3. |
| Playwright browser MCP (`BROWSER`, MADR-0009 #207) | stdio → npx `@playwright/mcp` (pinned 0.0.83; pin-time registry audit by `install.sh` — npx re-resolves per session) | Ephemeral-profile browser automation for user-journey verification against coach-web dev/qa lanes; loopback-origin allowlist; @developer/@devops only. |
| OpenRouter MCP (`OPENROUTER`) | remote streamable-HTTP | OAuth handled by OpenCode on first use; no stored token. |
| LLM inference | HTTPS (OpenRouter API; optional OpenAI-compatible EPFL RCP API) | Defaults and every agent assignment remain `openrouter/<model>`; four `epfl-ai/<model>` entries require deliberate selection and `EPFL_AI_API_KEY` (MADR-0034). |
| Herdr agent runtime (MADR-0005, #148) | Unix socket `~/.config/herdr/herdr.sock` + real PTY panes | Technology Layer node on VIDAR — hosts OpenCode TUI panes, reports agent lifecycle (working/blocked/idle); pinned v0.9.5 binary installed by `install.sh`; strictly local (no SSH remote). |
| CI | GitHub Actions | JSONC validation + diff-scoped Gitleaks scan per PR (pinned gitleaks-action v3.0.0); full-history scan runs in the scheduled deep-validation workflow (MADR-0003). |

### 3.3 Scope Decisions

- **In scope:** agent definitions, permission model, provider wiring (OpenRouter plus the four-model EPFL exception in MADR-0034), MCP server wiring, skills library, install script, CI pipeline, SCRUM board automation, architecture documentation, Herdr agent-runtime integration (pinned binary install + documented integration-file lifecycle, MADR-0005).
- **Out of scope:** the OpenCode runtime itself (upstream product), MCP server implementations (separate repos, e.g. coach), EPFL work configuration (`opencode-work-config`), cloud infrastructure repos (`iaac-*`), Herdr's own internals (upstream product — this repo pins and installs the binary; it does not track Herdr-owned integration files).

## 4. Solution Strategy

The architecture follows four strategic pillars:

1. **Agent-spec-driven configuration.** Every agent is a Markdown file (`agents/<name>.md`) with YAML frontmatter (model, temperature, permission rules) and a prompt body defining its mandate. The configuration is data, not code — reviewable, diffable, and CI-validated.

2. **Skills as knowledge modules.** Domain knowledge (governance, SCRUM board operations, diagramming, IaC, TDD, …) lives in `skills/<name>/SKILL.md` and is activated contextually. This keeps agent prompts lean and knowledge versioned. CI enforces the skill inventory.

3. **MCP as the only integration layer.** Agents never touch platforms directly; all platform access (GitHub, Intervals.icu, OpenRouter) flows through scoped MCP servers with explicit per-agent permission patterns (allow/deny, last-match-wins). Secrets are provisioned via `{env:VAR}` interpolation from profile-scoped files (`.secrets-home.env` / `.secrets-work.env`, mode 600) sourced inside the `oc-home` / `oc-work` wrapper subshells (MADR-0010) — no global rc sourcing, no systemd import — and never stored in the repo. Bare `opencode` is unsupported for secret-bearing work.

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
    System_Ext(google_api, "Google Workspace", "Gmail / Calendar / Drive — PO account, read-only")

    Container_Boundary(home_profile, "HOME OpenCode Profile (installed to ~/.config/opencode)") {
        Container(opencode_jsonc, "opencode.jsonc", "JSONC", "Provider scoping, default agent + mode gating, MCP server registry, env interpolation")
        Container(agents, "Agent Specs (7)", "Markdown + YAML frontmatter", "Mandates, models, permission rules per agent")
        Container(skills, "Skills (25)", "Markdown", "Governance, SCRUM board, arc42, mermaid, IaC, TDD, KIS & YAGNI, ...")
        Container(installer, "install.sh", "Bash", "Path-independent symlinking into ~/.config/opencode")
        Container(ci, "CI Pipeline", "GitHub Actions", "JSONC validation, agent/skill presence, diff-scoped Gitleaks scan")
        Container(arc42docs, "arc42 Docs", "Markdown", "Architecture documentation (this tree)")
    }

    Container_Boundary(mcp_servers, "MCP Servers (native binary / local container / remote)") {
        Container(mcp_github, "GITHUB MCP", "Native binary process", "Board & repo operations as @fpittelo")
        Container(mcp_reviewer, "GITHUB_CODE_REVIEWER MCP", "Native binary process", "Formal PR reviews as @devfpittelo (SoD) + issue AC reads (#526)")
        Container(mcp_security, "GITHUB_SECURITY MCP", "Native binary process", "Code/secret/dependency alerts, read-only (MADR-0011)")
        Container(mcp_coach, "COACH_MAIN MCP", "Rootless Podman container (MADR-0024)", "Intervals.icu coaching on coach:latest")
        Container(mcp_browser, "BROWSER MCP", "npx @playwright/mcp (pinned, stdio)", "Ephemeral-profile browser automation, loopback-origin allowlist (MADR-0009)")
        Container(mcp_google, "GOOGLE_WORKSPACE MCP", "Rootless Podman container (tag+digest pinned)", "Read-only Gmail/Calendar/Drive for @architect — 7 read tools, untrusted content (MADR-0035)")
        Container(mcp_openrouter, "openrouter MCP", "Remote streamable-HTTP", "Model catalog & docs lookup, OAuth")
    }

    Container(herdr_runtime, "Herdr Agent Runtime", "Native binary (pinned v0.9.5, SHA256-verified)", "PTY pane host + lifecycle state server (MADR-0005); integration plugins in ~/.config/opencode are untracked and Herdr-owned")

    Rel(fpittelo, agents, "Owns & approves")
    Rel(agents, mcp_github, "Board ops via", "GITHUB_* tools")
    Rel(agents, mcp_reviewer, "Reviews via (code-reviewer only)", "GITHUB_CODE_REVIEWER_*")
    Rel(agents, mcp_security, "Alert triage via (cyber-security read-only)", "GITHUB_SECURITY_*")
    Rel(agents, mcp_coach, "Coaching via (coach only)", "COACH_MAIN_* tools")
    Rel(agents, mcp_browser, "Journey verification via (developer/devops only)", "BROWSER_* tools")
    Rel(agents, mcp_google, "Explicitly requested Google reads via (architect only)", "GOOGLE_WORKSPACE_* tools")
    Rel(agents, mcp_openrouter, "Model catalog via", "openrouter_* tools")
    Rel(agents, openrouter_api, "Default LLM inference via", "HTTPS")
    Rel(agents, epfl_ai_api, "Deliberately selected HOME inference via", "OpenAI-compatible HTTPS")
    Rel(mcp_github, github, "Operates", "REST API")
    Rel(mcp_reviewer, github, "Reviews as @devfpittelo", "REST")
    Rel(mcp_coach, intervals, "Reads/writes training data", "HTTPS")
    Rel(mcp_google, google_api, "Read-only Gmail/Calendar/Drive (scope-bounded)", "Google APIs over HTTPS")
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
| `skills/*/SKILL.md` (25) | Versioned domain knowledge activated on demand | Skill frontmatter (`name`, `description`) |
| `install.sh` | Path-independent installation (symlinks from `SCRIPT_DIR`) into `~/.config/opencode`; provisions `profiles.sh` with the `oc-home()` wrapper and migrates secrets to profile-scoped files (MADR-0010); installs the pinned `github-mcp-server` and Herdr binaries (SHA256-verified, idempotent) | Bash (per-pane wrapper subshells `oc-home` / `oc-work`, MADR-0010) |
| `.github/workflows/ci.yml` | Zero-warning gate: JSONC validation, agent/skill presence inventory, diff-scoped Gitleaks scan per PR (pinned gitleaks-action v3.0.0); full-history scan runs in the scheduled `deep-validation.yml` (MADR-0003) | GitHub Actions |
| MCP servers | Platform integration with credential isolation; SoD via separate server + machine account | MCP stdio (native binary / rootless Podman / npx) / streamable-HTTP (remote) |
| `GOOGLE_WORKSPACE` MCP (MADR-0035, #539) | Read-only Gmail/Calendar/Drive for `@architect` only: pinned public image (tag+digest), on-demand stdio container, seven read tools, six read-only scopes, one account; untrusted-content boundary (no propagation) | MCP stdio over `podman run -i`; Google APIs over HTTPS; loopback OAuth callback `127.0.0.1:8765`; credential mounts (`/run/secrets/google-oauth-client.json` ro, `/app/store_creds` rw) |
| Herdr runtime (MADR-0005) | Hosts OpenCode TUI panes as real PTYs; reports agent lifecycle (working/blocked/idle); sessions survive detach (`ctrl+b q` → `herdr`) and server restarts | `herdr` CLI (client/server), Unix socket `~/.config/herdr/herdr.sock`, integration plugins in `~/.config/opencode/` (untracked, Herdr-owned) |

**Permission model invariants (enforced since #68, extended by #108, #150):**
- `@code-reviewer`: `GITHUB_*: deny` then `GITHUB_CODE_REVIEWER_*: allow` — acts ONLY as `@devfpittelo`. Since #526 the reviewer server also carries the `issues` toolset (AC reads before scope assessment) and the four write-capable `issues` tools (`issue_write`, `add_issue_comment`, `sub_issue_write`, `update_issue_comment`) are denied at the tool level **after** the namespace allow (last-match-wins), with the exact toolset set, deny set/order and the `--features`/`--read-only` bans machine-pinned by gate 9 (MADR-0022 addendum 2026-12-13).
- All other agents: `GITHUB_*: allow` then `GITHUB_CODE_REVIEWER_*: deny` — cannot impersonate the reviewer.
- Global default-deny baseline (#150): `opencode.jsonc` denies `COACH_MAIN_*` at the root `permission` level — built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit zero Coach MCP access. `COACH_MAIN` is the single Coach server (`coach:latest`); the dev/qa toggle keys retired (#500).
- `@coach` only: `COACH_MAIN_*: allow` — Coach MCP is coach-only (SoD); `agents/coach.md` is the sole allow whitelist.
- All other agents: `COACH_MAIN_*: deny` (explicit per-agent backstop of the global baseline).
- `@architect` and `@coach` only: `OPENROUTER_*: allow`; all other agents `OPENROUTER_*: deny` (supersedes #67's "all agents" rule; key case renamed from `openrouter_*` by #510).
- Global default-deny baseline (#207, MADR-0009): `opencode.jsonc` denies `BROWSER_*` at the root `permission` level — built-in subagents (`explore`, `general`, `task`) and any unconfigured persona inherit zero browser access.
- `@developer` and `@devops` only: `BROWSER_*: allow` — Playwright browser MCP (ephemeral profile, loopback-origin allowlist) for coach-web dev/qa user-journey verification; all other agents `BROWSER_*: deny` (explicit per-agent backstop).
- Global default-deny baseline (MADR-0011): `opencode.jsonc` denies `GITHUB_SECURITY_*` at the root `permission` level. The `GITHUB_ACTIONS` MCP namespace retired with its server (MADR-0022, #401) — CI triage is re-homed on the pinned `gh` CLI under the bash `permission.bash` deny tail (destructive/bypass set + retired write equivalent root-denied; @devops-only write carve-out; @developer read-only list/view/watch).
- `GITHUB_SECURITY_*`: `@cyber-security` only, with `--read-only` flag enforced at process startup and raw secret redaction rules; all other agents deny.
- Global default-deny baseline (#539, MADR-0035): `opencode.jsonc` denies `GOOGLE_WORKSPACE_*` at the root `permission` level. `agents/architect.md` is the **sole** allow (explicitly requested read-only Gmail/Calendar/Drive retrieval); every other agent denies it explicitly, so raw Google content cannot enter a second agent's turn (behavioural propagation rules in `agents/architect.md`; machine enforcement stops at the allowlist + read-only scopes/tool filtering + permission rules). The server contract (pinned image, one launch payload, hardening, mounts, environment allow/deny, credential denies) is pinned by `harness/config-validation/check_google_workspace_contract.py` (gate 20).
- **`GITHUB_ACTIONS_*` and `GITHUB_PROJECTS_*` retired (MADR-0022, #400/#401):** both MCP servers are removed. CI triage is re-homed on the pinned `gh` CLI under the bash tiers gate (Gate 16); the Projects v2 planning namespace, its server, and its `project`-scope PAT are removed. The execution SSOT remains the `status::*` labels + sprint markers (MADR-0013) — no Projects v2 surface exists in the config.
- The namespace-exclusivity invariant (COACH_* @coach-only #150, single `COACH_MAIN` server and `coach:latest` image pinned by the same gate as of #500; BROWSER_* @developer/@devops-only #207; GITHUB_SECURITY_* MADR-0011) is machine-enforced by `harness/config-validation/check_coach_exclusivity.py` (gate 9 of `harness/run-config-gate.sh`, invoked by `ci.yml` as the delegated config gate).

**Mode gating invariants (enforced since #149):**
- `opencode.jsonc` sets `"default_agent": "architect"` — every OpenCode session launches into the governed Solution Architect persona (`agents/architect.md` declares `mode: primary`).
- Built-in `build` and `plan` modes are disabled (`"agent": { "build": { "disable": true }, "plan": { "disable": true } }`) — the TUI mode switcher offers governed HOME SCRUM agents only.

### 5.3 Level 3

Not required at this stage — the profile is configuration, not layered code. Component-level detail may be added for the harness (`harness/`) if it grows.
