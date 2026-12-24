#!/usr/bin/env bash
# Native pre-flight gate for THIS configuration repository (MADR-0003, #131):
# zero Docker, fail-fast - the native twin of the per-PR CI gate (ci.yml).
# Usage: harness/run-config-gate.sh [REPO_ROOT]   (default: this repo)
#
# TIER A of the two-tier config validation doctrine (#479, arc42 §1.2):
# per-push cost tracks real-repo invariants ONLY. Every invariant that used to
# be reachable solely through a `test_*.py` regression suite (#371 removed the
# back-to-back standalone checker runs) is re-expressed here as a DIRECT
# checker invocation against the real repo — identical enforcement semantics,
# fail-closed, same exit code. The checker regression suites (negative
# fixtures + sandboxed behavioral suites) are TIER B and run on the scheduled
# Deep Validation cadence (.github/workflows/deep-validation.yml), fully
# blocking under the MADR-0028 fail-closed rule. Mapping: harness/README.md §9.
set -euo pipefail
REPO_ROOT="${1:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
cd "${REPO_ROOT}"
fail() { echo "FAIL run-config-gate: $1" >&2; exit 1; }
# Gates are numbered sequentially with NO denominator (#441): appending a gate
# must never require rewriting every other gate's index comment.
# gate 1 opencode.jsonc parses as JSON after comment stripping (port of ci.yml's
# validator; quoted heredoc = no bash expansion, so plain Python quoting).
python3 - <<'PY' || fail "opencode.jsonc is not valid JSONC"
import json, sys
def strip_jsonc(text):
    out, i, in_str, esc = [], 0, False, False
    while i < len(text):
        c = text[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
            out.append(c)
        elif c == "/" and text[i + 1:i + 2] == "/":
            while i < len(text) and text[i] != "\n":
                i += 1
            continue
        else:
            out.append(c)
        i += 1
    return "".join(out)
with open("opencode.jsonc", encoding="utf-8") as handle:
    try:
        json.loads(strip_jsonc(handle.read()))
    except json.JSONDecodeError as exc:
        sys.exit(f"Invalid JSONC: {exc}")
print("PASS run-config-gate: opencode.jsonc is valid JSONC")
PY
# gate 2 install.sh, the narrow github-mcp installer and freshen.sh must be
# valid bash.
bash -n install.sh || fail "install.sh fails 'bash -n'"
bash -n install-github-mcp.sh || fail "install-github-mcp.sh fails 'bash -n'"
bash -n freshen.sh || fail "freshen.sh fails 'bash -n'"
echo "PASS run-config-gate: install.sh, install-github-mcp.sh and freshen.sh syntax OK"
# gate 3 all 7 agent files exist.
for agent in architect coach code-reviewer cyber-security developer devops scrum-master; do
  test -f "agents/${agent}.md" || fail "missing agents/${agent}.md"
done
echo "PASS run-config-gate: agent files present"
# gate 4 all 16 skill directories exist: 14 HOME-authored + 2 vendored
# OpenRouter skills (#502, #649). The list is pinned to the on-disk set by the
# Tier B suite test_skill_inventory.py, so adding a skill cannot silently drift here.
for skill in arc42-documentation coach docker-expert fastmcp-builder gcp-docs github-scrum-board harness-engineering herdr home-governance madr-adr mermaid-diagrams openrouter-benchmarks openrouter-models opentofu-iac release-automation test-driven-development; do
  test -f "skills/${skill}/SKILL.md" || fail "missing skills/${skill}/SKILL.md"
done
echo "PASS run-config-gate: skill directories present"
# gate 19 vendored-content integrity (#502 AC3): every file listed in
# docs/vendor/openrouter-skills.md must hash-match its recorded SHA-256, and no
# unmanifested skills/openrouter-* directory may exist — catches local edits to
# vendored content and manifest desync, offline. Gate numbers are append-only
# (#441); this gate sits next to gate 4 because vendor integrity is an inventory
# invariant. Negative fixtures are Tier B (test_skill_inventory.py).
python3 harness/config-validation/check_vendor_integrity.py . || fail "check_vendor_integrity.py failed"
# gate 5-7 native docs validators (links, MADR schema, mermaid syntax).
python3 harness/docs-validation/check_links.py . || fail "check_links.py failed"
python3 harness/docs-validation/check_madr.py . || fail "check_madr.py failed"
python3 harness/docs-validation/check_mermaid.py --syntax . || fail "check_mermaid.py --syntax failed"
# gate 8 YAML front-matter validity for agents/*.md (#338 AC1-AC2): proper ---
# delimiters, YAML parseability (duplicate keys rejected), mandatory schema
# (description, mode, openrouter/<slug> model, temperature in [0, 2], non-empty
# permission mapping). Closes the #325 defect class (corrupted front-matter
# passed the indentation-insensitive namespace checker). Direct checker run:
# the negative-fixture suite is Tier B (test_check_agent_frontmatter.py).
python3 harness/config-validation/check_agent_frontmatter.py . || fail "check_agent_frontmatter.py failed"
# gate 9 namespace-exclusivity permission invariant (#150 AC1-AC3, #207 AC3 /
# MADR-0009, #365/MADR-0008, #573/MADR-0035, #576/MADR-0036, #581/MADR-0037,
# #592/MADR-0038, #635/MADR-0043): global default-deny baselines in
# opencode.jsonc, explicit per-agent restatement in agents/, and the sole allow
# whitelists (INTERVALS_* official remote connector — explicit @coach allow-list
# and ordered denies, root MCP resource denies, classification fixture and
# retired-secret absence; BROWSER_*, OPENROUTER_*, GITHUB_CODE_REVIEWER_*,
# GITHUB_OAUTH_*);
# GITHUB_OAUTH_* is allowed to five agents with ordered tool denies bound to
# the v2.4.2-measured inventory and the committed classification table (the
# SSOT for every tool's per-agent allow/deny decision and the reviewer
# exclude/deny set), governed rule order (GITHUB_OAUTH_*,
# GITHUB_CODE_REVIEWER_*) after GITHUB_*, last-match-wins resolution over the
# remaining GitHub namespaces, exact argv and empty-override environment
# pinned, the disabled GITHUB rollback entry (`enabled` exactly false,
# GITHUB_*: deny in every agent), the retired security-alert namespace absent
# by prefix, and the three-entry command+environment fixture
# (github-mcp-servers.json). Direct checker run: the negative-fixture suite is
# Tier B (test_check_coach_exclusivity.py).
python3 harness/config-validation/check_coach_exclusivity.py . || fail "check_coach_exclusivity.py failed"
# gate 10 BROWSER launch-flag invariant (#219 AC3 / MADR-0009): the mcp.BROWSER
# command array carries the mandated hardening flags — --isolated (ephemeral
# profile), --no-webmcp (WebMCP tool-poisoning vector), a loopback
# --allowed-origins allowlist (localhost + 127.0.0.1), and a scoped /tmp
# --output-dir. Direct checker run: the negative-fixture suite is Tier B
# (test_check_browser_launch_flags.py).
python3 harness/config-validation/check_browser_launch_flags.py . || fail "check_browser_launch_flags.py failed"
# gate 11 bash tier root-baseline integrity + clean agent inheritance (#340,
# superseding the MADR-0004/#320 five-file drift guard; #350 flow-style +
# pinned non-inheritance shapes; MADR-0027/#463 carve-out canary;
# MADR-0029/#475 wrapper family): the root permission.bash block is pinned to
# the MADR-0015 baseline (allow head + ask tier + frozen deny tail,
# order-sensitive), the last-match-wins truth table and the per-segment
# compound table hold, and each agent spec either inherits the root baseline
# (no bash key / no root re-statements) or matches its pinned order-sensitive
# shape. Direct checker run: the fixture suite is Tier B
# (test_check_bash_permission_tiers.py).
python3 harness/config-validation/check_bash_permission_tiers.py . || fail "check_bash_permission_tiers.py failed"
# gate 12 gitleaks allowlist + tracked-runtime-artifact gate (#448): no opencode
# runtime artifact (service.json, cli.json) may ever be TRACKED — the #405
# `git add -A` class that put a daemon credential in public history for 22
# days — and the incident's .gitleaks.toml allowlist must stay exactly ONE
# entry, attached to a rule with condition = "AND", scoped to the public commit
# fd15509 + the anchored service.json path, carrying no secret material.
# Direct checker run: the git-backed fixture suite is Tier B
# (test_check_gitleaks_allowlist.py).
python3 harness/config-validation/check_gitleaks_allowlist.py . || fail "check_gitleaks_allowlist.py failed"
# gate 13 external-prerequisite inventory (#441): every external command the
# config invokes is declared and correctly guarded — MCP command[0] launchers
# must be declared (the #435 npx class), a `command -v` entry must have its
# guard line in install.sh, a `provisioned` entry must be installed by the
# script itself, `unjustified` always fails, and a guarded entry that is no
# longer invoked is a stale-inventory finding. Direct checker run: the
# negative-fixture suite is Tier B (test_check_external_prerequisites.py).
python3 harness/config-validation/check_external_prerequisites.py . || fail "check_external_prerequisites.py failed"
# gate 14 installed-posture freshness (#449 AC2a, MADR-0029 C3): the installed
# $HOME/.config/opencode/opencode.jsonc must carry EVERY deny entry of the
# pinned root deny tail and resolve representative wrapper commands to deny in
# order — the #423 boot-chain class (a stale symlink or a replaced copy
# silently drops the denies). Explicit SKIP (exit 0) when no HOME-profile
# install exists (bare CI runners). Direct checker run: the fixture suite is
# Tier B (test_check_installed_posture_freshness.py).
python3 harness/config-validation/check_installed_posture_freshness.py . || fail "check_installed_posture_freshness.py failed"
# gate 17 DoD closeout workflow blast radius (#481 AC11, R5-C12): the
# closeout signal workflow's report-only contract is machine-checkable —
# job-level permissions exactly {contents/checks/statuses/pull-requests:
# read, issues: write}, no top-level permissions block, zero secrets refs,
# checkout persist-credentials: false, a write surface limited to
# issue-comment create/update (zero issue-close/label/status/check-run
# writes), the always-exit-0 contract, push-to-main trigger + concurrency
# group, and the single-job CI-scoping preconditions in ci.yml. Wired as the
# SUITE per #481 AC11 ("a suite executed by no gate is advisory only"):
# negative fixtures + the real-repo positive control in one unittest run —
# the suite IS the direct check (the DoD closeout suite precedent, < 1 s,
# keeping the Tier A budget).
python3 harness/config-validation/test_check_dod_closeout_workflow.py || fail "test_check_dod_closeout_workflow.py failed"
# gate 18 DoD closeout verifier logic (#481 AC12, R5-C13): the tri-state fact
# verification — native closing-linkage issue derivation, squash/CI/DV/
# review/traceability facts, bounded-window DV pending semantics, comment
# rendering — as a stdlib unittest suite with negative fixtures, importing
# the exact module the dod-closeout workflow executes at runtime.
python3 harness/config-validation/test_dod_closeout_verifier.py || fail "test_dod_closeout_verifier.py failed"
# gate 20 github-mcp-server installer + weekly timer invariants (#592,
# MADR-0038): install.sh carries no github-mcp version or checksum literal and
# calls the narrow installer; install-github-mcp.sh verifies the checksum before
# extraction (no attestation step — residual R8 accepted), locks and isolates the tool-list check,
# activates atomically with rollback copy and 0600 record; the weekly systemd
# user timer runs only the installer and touches no credential, profile/config
# or background service. Direct checker run: the negative-fixture suite is
# Tier B (test_check_github_mcp_installer.py); the behavioral installer suite
# is test_install_github_mcp.py.
python3 harness/config-validation/check_github_mcp_installer.py . || fail "check_github_mcp_installer.py failed"
# gate 25 Hostinger API MCP invariants (#623, MADR-0041): one enabled V2
# mcp.servers.HOSTINGER hosted remote entry (exact URL, OAuth defaults, no
# oauth/headers/command/environment/API key, codemode/pool off, finite pinned
# timeout); no HOSTINGER_API_TOKEN anywhere in opencode.jsonc or agents/*.md;
# root HOSTINGER_* deny + built-in MCP resource denies + skill namespace deny
# for HOSTINGER:*; exact per-agent tier allow/delete-deny sets bound
# bidirectionally to the committed 7-tool classification fixture (read/
# write/delete; unknown rule names fail; no wildcard allow anywhere); and
# non-executing last-match-wins permission-engine probes for every agent.
# Direct checker run: the negative-fixture suite is Tier B
# (test_check_hostinger_mcp.py).
python3 harness/config-validation/check_hostinger_mcp.py . || fail "check_hostinger_mcp.py failed"
# gate 26 skill YAML front-matter validity (#642 AC2-AC3): every on-disk
# skills/*/SKILL.md opens with a --- delimited YAML mapping (duplicate keys
# rejected) carrying a mandatory non-empty name exactly equal to the parent
# skill directory and a non-empty, non-whitespace description. Scope is
# derived dynamically from disk and fails closed when skills/ is missing or
# empty; unknown keys are tolerated. Direct checker run: the negative-fixture
# suite is Tier B (test_check_skill_frontmatter.py).
python3 harness/config-validation/check_skill_frontmatter.py . || fail "check_skill_frontmatter.py failed"
# gate 27 skill-scoping allowlists + default-deny skill baseline (#650 AC4,
# MADR-0044): root and every agent permission.skill carry "*": deny first and
# "HOSTINGER:*": deny last, zero wildcard allows, zero INTERVALS skill keys;
# every agent matches the pinned allowlist matrix bidirectionally; allowed
# skill names resolve to an on-disk skills/<name>/SKILL.md or the pinned
# non-repo allowlist (grilling, opencode, report) with unknown/unpinned names
# failing closed; non-executing last-match-wins probes cover the root-only
# built-in subagents, @coach, the @architect-only OpenRouter skills, the
# six-agent coach deny, unknown external skills and HOSTINGER:* skills.
# Direct checker run: the negative-fixture suite is Tier B
# (test_check_skill_scoping.py).
python3 harness/config-validation/check_skill_scoping.py . || fail "check_skill_scoping.py failed"
echo "PASS run-config-gate: all gates green (${REPO_ROOT})"
