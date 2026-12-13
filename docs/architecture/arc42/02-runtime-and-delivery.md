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

## 2. Deployment View

| Node | Hosts | Infrastructure |
| :--- | :--- | :--- |
| Local workstation (VIDAR, Linux) | OpenCode runtime, agent/skill profile (`~/.config/opencode/`), profile-scoped secrets files (`.secrets-home.env` / `.secrets-work.env`, mode 600, MADR-0010), `github-mcp-server` native binary (`~/.local/bin/`, pinned v2.2.0, checksum-verified by `install.sh`) | Bare metal |
| Podman runtime (local, rootless) — MADR-0024 D1 | MCP server containers: `COACH_MAIN` (single Coach server on `coach:latest`; the dev/qa toggle retired, #500); harness container fallback (`harness/run.sh`) | Rootless Podman (daemonless, no root-equivalent socket); runtime presence **verified** by `install.sh` (fail-closed — a `command -v` presence check; it does not assert rootless mode or subuid ranges), not provisioned; tokens injected via environment, the single Coach image pre-pulled at install time (`--policy=missing`) and pulled at run time with `--pull=missing` (MADR-0024 D2). **State after #417/#418:** `install.sh` requires and pre-pulls through `podman`, the `COACH_*` MCP command spawns `podman` (#417), and `harness/run.sh` resolves its container fallback from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418), with the rootless-correct `--userns=keep-id` non-root bound in place of `--user 1000:1000`. CI workflows and `harness/docker/**` images stay Docker-based |
| GitHub Actions runners (ubuntu-latest) | CI pipeline jobs (JSONC validation, Gitleaks via Docker) | GitHub-hosted |
| OpenRouter SaaS | LLM inference + `OPENROUTER` remote MCP endpoint | Public HTTPS, OAuth |
| Intervals.icu SaaS | Training analytics backend for Coach MCP | HTTPS API |

**Installation flow:** `install.sh` symlinks profile files from the repo checkout (`SCRIPT_DIR`-relative, path-independent since #68) into `~/.config/opencode/`, provisions `profiles.sh` with the per-pane `oc-home()` wrapper, and migrates secrets to the profile-scoped file. Secrets are sourced per-pane inside the wrapper subshell; the systemd user environment is retired and verified secret-free post-install (see `03-cross-cutting-and-security.md` §1.3, MADR-0010).

**Infrastructure-as-code:** none for this repo itself (it is configuration, not deployed infrastructure). Cloud workloads are governed in separate `iaac-*` repositories (OpenTofu, per `opentofu-iac` skill).
