# OpenCode Home Configuration

**Personal AI agents, skills, MCP tools, and global profile** for Frederic Pitteloud (@fpittelo).

This repository implements the **Golden Architecture v3.1** — decoupled from enterprise work agents, MCP servers, and data, with native workspace scoping, `{env:VAR}` secret interpolation, and zero hardcoded credentials. [MADR-0034](docs/adr/0034-enable-selective-epfl-ai-inference-in-home-profile.md) records the explicit provider-only exception: four optionally selectable EPFL AI models; WORK/professional content remains out of scope.

## Repository Structure

```
opencode-home-config/
├── .github/workflows/
│   ├── ci.yml                  # Native per-PR quality gate + Gitleaks scan
│   ├── deep-validation.yml     # Scheduled deep checks (render validation, full-history scan)
│   └── harness-image-build.yml # On-demand runner image builds
├── .gitignore
├── install.sh                 # Idempotent Linux/WSL bootstrap
├── opencode.jsonc            # Global default profile for HOME
├── agents/                   # HOME SCRUM Team Agents (7)
│   ├── architect.md
│   ├── coach.md
│   ├── code-reviewer.md
│   ├── cyber-security.md
│   ├── developer.md
│   ├── devops.md
│   └── scrum-master.md
├── docs/                     # arc42 architecture, MADRs (23), guides, and history/
│   ├── Admin-and-User-Guide.md
│   ├── adr/
│   ├── architecture/arc42/
│   └── history/
├── harness/                  # SSOT quality gate runner, config & docs validators
│   ├── README.md
│   ├── config-validation/
│   ├── docker/               # Runner images (deep-validation / image-build workflows)
│   ├── docs-validation/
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
└── tests/                    # Regression test suites (per-pane profile selection)
    └── test_per_pane_profile_selection.py
```

**Vendored skills:** the nine `openrouter-*` skills are byte-identical, instruction-only copies of [`OpenRouterTeam/skills`](https://github.com/OpenRouterTeam/skills) pinned at commit `a110aad6072364da5e8017efc7a7873262164b11` (2026-12-08) — provenance, per-file SHA-256 and the bump procedure live in [docs/vendor/openrouter-skills.md](docs/vendor/openrouter-skills.md).

## Installation

**Prerequisite — container runtime (WSL2 side):** install rootless Podman manually inside WSL2 (`sudo apt-get install -y podman`), give your user `/etc/subuid` + `/etc/subgid` ranges, and confirm it with `podman info` (`rootless: true`) — without the ranges rootless startup fails. `install.sh` verifies that `podman` is on `PATH` (fail-closed, **presence only** — it does not assert rootless mode or the subuid ranges) and never installs it (installation needs root; [MADR-0024](docs/adr/0024-adopt-podman-as-the-local-container-runtime-for-mcp-servers.md)). The `COACH_*` MCP servers run on it (`podman run -i --rm --pull=missing …`, MADR-0024 D1/D2 — #417); the `harness/run.sh` container fallback resolves the same runtime from a single `CONTAINER_RUNTIME` token (default `podman`, env-overridable — #418). CI-side runner images stay Docker-based (MADR-0024 D1).

```bash
git clone git@github.com:fpittelo/opencode-home-config.git ~/projects/opencode-home-config
cd ~/projects/opencode-home-config
chmod +x install.sh && ./install.sh
```

Then populate `~/.config/opencode/.secrets-home.env` with your API keys (file is created with `chmod 600`).

## 🧩 Per-pane profile selection (oc-home / oc-work)

**Current machine state (Product Owner confirmation, 2026-12-18, #595 and #596):**
only the HOME profile is installed on the HOME machine. The WORK profile was
removed there, including its files and its secrets file, and the WORK
configuration is not in use on any machine. `oc-work` and the WORK secrets file
below describe the mechanism of a second profile, not the current state of this
machine.

OpenCode loads its config once at startup and never hot-reloads. Instead of a global
symlink flip — where the *last install wins* and any instance started after the flip
silently picks up the other profile — the installer provisions
`~/.config/opencode/profiles.sh` with per-pane wrappers:

```bash
oc-home   # runs opencode with the HOME profile (this repo) for that pane only
oc-work   # second-profile mechanism: runs opencode with a WORK profile (opencode-work-config) for that pane only
```

**How it works:** each wrapper sources its profile-scoped secrets file
(`~/.config/opencode/.secrets-home.env` for HOME; the second-profile mechanism
defines `.secrets-work.env` for WORK — mode 600) inside a
subshell with `set -a` / `set +a`, prefix-assigns `OPENCODE_CONFIG` and
`OPENCODE_CONFIG_DIR` to the profile repo, and ends in `exec opencode "$@"`.
`.secrets-home.env` is the only profile-scoped secrets file present on the HOME
machine. Secrets never persist in the pane shell and are never printed. `install.sh` sources
the snippet from `.bashrc` and `.profile`, and no longer manages a shared
`.secrets.env`: a populated shared file is migrated into `.secrets-home.env`
(mode 600) and removed; the systemd user-environment secret import is retired
(previous imports are unset and verified absent).

**Config-merge caveat:** the global symlink config (`opencode.jsonc`/`agents`/`skills`
pointing to this repo) remains the **base layer** for bare `opencode`; env-var configs
are **merged** over it, so non-conflicting keys (agents, skills, MCP entries) from the
global layer stay visible in every pane. Secrets cannot leak through the config layer:
every MCP environment value is `{env:VAR}`-only or empty — CI-enforced (gitleaks +
config gate).

**⚠️ Bare `opencode` is unsupported for secret-bearing work:** it loads only the
global symlink layer with no profile-scoped secrets. Always launch the HOME profile
via `oc-home` (a second profile, if installed, via its own wrapper, e.g. `oc-work`).

**Trap — if a second profile is installed, never run its install.sh while instances are running:**
either installer flips the global symlinks; any opencode instance started afterwards
silently picks up the flipped profile (non-deterministic mixed state). Close running
instances first, run the installer, then restart your panes.

**Herdr (VIDAR):** the per-pane wrappers allow a HOME and a WORK context to run
simultaneously — one tab/pane per context, launching `oc-home` in one pane and
`oc-work` in the other; `herdr agent list` recognizes each OpenCode instance
independently. With the WORK profile removed, only `oc-home` is installed today;
the simultaneous HOME/WORK arrangement describes the second-profile mechanism.
Invariant: pane **screen history
stays OFF** — pane output may contain secrets/personal data; never enable capture,
never scrape pane content.

**Residual risks (STRIDE review #253 / MADR-0010, accepted):**

1. Same-UID `/proc/<pid>/environ` exposure of a running pane's environment (RR1).
2. Shared `~/.local/share/opencode/` (`auth.json`, `mcp-auth.json`, session DB, logs,
   tool output) — **explicit PO risk-acceptance (@fpittelo, 2026-10-10)**: provider
   OAuth logins are global; switching profiles does not switch identities.
3. Config-merge key leakage across profiles via the global base layer (RR3) —
   mitigated by the `{env:}`-only invariant (CI-enforced) and documented above.
4. Herdr screen history must stay OFF — re-verify after Herdr or opencode upgrades.
5. Pane children inherit that pane's profile secrets — never run untrusted code from
   a profile pane.
6. The systemd user environment must be secret-free post-migration — `install.sh`
   unsets and verifies; re-check after upgrades.
7. Secrets files live outside any repo — host backups and dotfile copies are
   secret-bearing; keep them out of any synced store.
8. The legacy shared `.secrets.env` is emptied/removed after migration — do not
   recreate it; the wrappers no longer read it.
9. If a second profile is installed, its installer (WORK installer, work repo #177)
   still rewrites `profiles.sh` wholesale and removes `oc-home()`; re-run HOME
   `install.sh` to restore it (mirrored fix tracked in the work repo).

## Recommended Directory Structure on VIDAR

```
~/projects/
├── opencode-home-config/          ← this repo (HOME config, global default)
├── opencode-work-config/           ← second-profile mechanism: EPFL work config (GitLab, via VPN)
├── HOME/                           ← personal projects (HOME profile)
│   └── my-personal-project/
└── WORK/                           ← second-profile mechanism: EPFL work projects (WORK profile)
    └── my-epfl-service/
```

The `opencode-work-config/` and `WORK/` entries describe the layout of a second
profile; they are not present on the HOME machine today (WORK profile removed,
Product Owner confirmation, 2026-12-18, #595 and #596). The
[Migration Plan v3.1 (historical)](docs/history/opencode-config-migration-plan-v3.1.md), Section 5
records how the WORK profile was historically activated inside `~/projects/WORK/`
projects — historical record, not current guidance.

## Security

- **Zero hardcoded secrets:** All credentials use `{env:VAR}` interpolation.
- **Profile-scoped secrets:** `~/.config/opencode/.secrets-home.env` is the only
  profile-scoped secrets file present (the second-profile mechanism defines
  `.secrets-work.env` for WORK), mode 600, sourced only inside the per-pane wrapper
  subshell (never committed, covered by `.gitignore`).
- **Directory hardening:** `~/.config/opencode` is mode 700; `install.sh` fails
  closed if any secrets file is group/world-readable.
- **Gitleaks scanning:** CI pipeline scans every push and PR.

## Governance

This repository follows the HOME SCRUM trunk+tag lifecycle (MADR-0017): `main` is the single persistent trunk; feature branches squash-merge into `main` only; releases are semantic tags `vX.Y.Z` + GitHub Releases cut from `main` under one explicit PO approval. All merges require 100% clean CI.

The GitHub Projects board **`HOME Squad Planning`** is **RETIRED** (MADR-0022, #400): the execution SSOT is and remains the `status::*` issue labels + sprint-marker sub-issues — every board transition runs on labels alone. No Projects v2 field writes are possible or expected. Milestones are retired (MADR-0013); agents manage the full lifecycle with zero PO clicks.

---

**Architecture:** Golden Architecture v3.1  
**Author:** `@architect` (HOME SCRUM Squad)  
