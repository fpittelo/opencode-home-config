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

### 1.3 Scenario: Google Workspace read-only retrieval (stdio, on demand) — MADR-0035

**Trigger:** `@fpittelo` asks `@architect`, in the current turn, for specific Gmail/Calendar/Drive information (query, period, event, message, or object named). Nothing runs in the background.

```mermaid
sequenceDiagram
    participant PO as @fpittelo
    participant ARCH as @architect
    participant OC as OpenCode runtime
    participant POD as Rootless Podman
    participant GW as GOOGLE_WORKSPACE MCP (container)
    participant G as Google APIs (PO account)

    PO->>ARCH: current-turn request (query/period/object named)
    ARCH->>OC: MCP tool call (GOOGLE_WORKSPACE_*)
    OC->>POD: podman run -i --rm --pull=missing … (one /bin/sh -c payload, stdio)
    POD->>GW: start (read-only rootfs, keep-id, no LOG_DIR)
    GW-->>POD: stderr path-only file-log setup error (tolerated, startup continues)
    ARCH->>GW: tools/list (exactly 7 read tools)
    alt no valid token yet
        GW->>POD: bind callback listener on 8765 (first OAuth use)
        GW-->>PO: authorization URL (offline consent not possible)
        PO->>GW: interactive consent (sole account, exactly 6 read-only scopes)
        GW->>GW: write account token to /app/store_creds (host-owned via keep-id)
    end
    GW->>G: scope-bounded read (minimum-output parameters)
    G-->>GW: requested data only
    GW-->>ARCH: tool result
    ARCH-->>PO: answer (raw content never propagated to other agents/artifacts)
    Note over GW,POD: listener persists until the MCP process/container exits — not only during consent
```

**Postconditions:** one ephemeral container per OpenCode-managed process; token store holds exactly one account token; no debug log, export, or download artifact is created (the only writable mount is the token directory, and `WORKSPACE_MCP_DISABLE_LOCAL_FILES=true`). **Failure modes:** missing/expired token → fresh interactive consent; credentials directory not writable → startup abort (missing `--userns=keep-id`); wrong audience/mode → consent blocked (never switch to External as a workaround). Provider-side processing of the architect transcript follows standard OpenRouter/provider terms — disclosed, not guaranteed (see `03` §3).

### 1.4 Scenario: Architecture Change → Documentation Update
**Trigger:** any change to agents, skills, MCP servers, or policies.

1. @architect identifies affected arc42 sections via the update-trigger table (`arc42-documentation` skill §4).
2. The arc42 update travels **in the same feature branch and PR** as the change.
3. @code-reviewer verifies documentation parity alongside the code/config change.

## 2. Deployment View

| Node | Hosts | Infrastructure |
| :--- | :--- | :--- |
| Local workstation (VIDAR, Linux) | OpenCode runtime, agent/skill profile (`~/.config/opencode/`), profile-scoped secrets files (`.secrets-home.env` / `.secrets-work.env`, mode 600, MADR-0010), `github-mcp-server` native binary (`~/.local/bin/`, pinned v2.2.0, checksum-verified by `install.sh`) | Bare metal |
| Podman runtime (local, rootless) — MADR-0024 D1 | MCP server containers: `COACH_MAIN` (single Coach server on `coach:latest`; the dev/qa toggle retired, #500) and `GOOGLE_WORKSPACE` (MADR-0035 — on-demand stdio, exact tag+digest `2.10.2@sha256:e245aad8…`, read-only rootfs, `--userns=keep-id`, dropped caps, `no-new-privileges`, `--memory=512m`, `--cpus=2`, `--pids-limit=128`, hardened `/tmp`, single `127.0.0.1:8765:8765` publication, client JSON mounted read-only + token directory read-write); harness container fallback (`harness/run.sh`) | Rootless Podman (daemonless, no root-equivalent socket); runtime presence **verified** by `install.sh` (fail-closed — a `command -v` presence check; it does not assert rootless mode or subuid ranges), not provisioned; tokens injected via environment, the Coach image pre-pulled at install time (`--policy=missing`) and pulled at run time with `--pull=missing` (MADR-0024 D2), the Google image pre-pulled by exact digest the same way. **State after #417/#418:** `install.sh` requires and pre-pulls through `podman`, the `COACH_*` MCP command spawns `podman` (#417), and `harness/run.sh` resolves its container fallback from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418), with the rootless-correct `--userns=keep-id` non-root bound in place of `--user 1000:1000`. CI workflows and `harness/docker/**` images stay Docker-based |
| GitHub Actions runners (ubuntu-latest) | CI pipeline jobs (JSONC validation, Gitleaks via Docker) | GitHub-hosted |
| OpenRouter SaaS | LLM inference + `OPENROUTER` remote MCP endpoint | Public HTTPS, OAuth |
| Intervals.icu SaaS | Training analytics backend for Coach MCP | HTTPS API |

**Installation flow:** `install.sh` symlinks profile files from the repo checkout (`SCRIPT_DIR`-relative, path-independent since #68) into `~/.config/opencode/`, provisions `profiles.sh` with the per-pane `oc-home()` wrapper, and migrates secrets to the profile-scoped file. Secrets are sourced per-pane inside the wrapper subshell; the systemd user environment is retired and verified secret-free post-install (see `03-cross-cutting-and-security.md` §1.3, MADR-0010). Since #539 the installer also creates/protects `~/.config/opencode/google-workspace-mcp/{,credentials}` at mode 700 (umask 077 — it never reads, writes, or prints the PO's client JSON or tokens), verifies the client JSON is owner-only when present, and pre-pulls the exact `google_workspace_mcp` digest (missing-only).

**Infrastructure-as-code:** none for this repo itself (it is configuration, not deployed infrastructure). Cloud workloads are governed in separate `iaac-*` repositories (OpenTofu, per `opentofu-iac` skill).
