#!/usr/bin/env python3
"""Enforce the namespace-exclusivity permission invariant (#150 AC1-AC3, #207 AC3).

Defense-in-depth scoping for the governed MCP namespaces, verified in one
pass per namespace:

  1. Global baseline: the root ``permission`` object of opencode.jsonc denies
     every canonical namespace pattern, so built-in subagents (explore,
     general, task) and any unconfigured persona have zero access by default.
  2. Per-agent explicit restatement: every agent spec in agents/ states every
     canonical namespace pattern of every governed namespace explicitly in
     its YAML front-matter.
  3. Sole allow whitelists: only the designated agent specs may allow a
     namespace; every other agent must deny it explicitly.

Governed namespaces (#150 for COACH_*, #207/MADR-0009 for BROWSER_*, #252 /
MADR-0011 for the extended GitHub MCP namespaces, #311/MADR-0014 for the
Projects v2 planning namespace, #365/MADR-0008 for the OpenRouter MCP and
code-reviewer GitHub namespaces — audit finding D2):

  ==================  ==========================  ============================
  Namespace           Canonical patterns          Sole allow whitelist
  ==================  ==========================  ============================
  COACH_*             COACH_MAIN_*                coach.md
  BROWSER_*           BROWSER_*                   developer.md, devops.md
  GITHUB_SECURITY_*   GITHUB_SECURITY_*           cyber-security.md
  OPENROUTER_*        OPENROUTER_*                architect.md, coach.md
  GITHUB_CODE_REVIEWER_*  GITHUB_CODE_REVIEWER_*  code-reviewer.md
  GOOGLE_WORKSPACE_*  GOOGLE_WORKSPACE_*          architect.md
  ==================  ==========================  ============================

GITHUB_ACTIONS (#252, MADR-0011) is retired by MADR-0022 (#401): the
`GITHUB_ACTIONS` server block, the `GITHUB_ACTIONS_*` root baseline and all
per-agent rules are removed, and the CI triage surface is re-homed on the
pinned `gh` CLI under the bash tiers gate (`check_bash_permission_tiers.py`,
Gate 16 — root deny tail + @devops write carve-out + @developer read-only
posture). This module enforces the remaining MCP namespaces only.

Partial-allow posture (#252, MADR-0011 C3): one designated agent may hold
specific tool-level permission keys inside an otherwise denied namespace
(``PARTIAL_ALLOW_POLICIES``). Those keys are required verbatim for that
agent and exempt from pattern drift; any other tool-level key — for the
partial-allow agent or anyone else — is pattern drift, so ad-hoc tool
grants outside the governed posture are rejected.

Any permission key outside the canonical namespace patterns is a pattern-drift
error (legacy server-name-as-key keys such as "COACH MAIN" must not return —
servers were renamed to space-free names by #108). The COACH_DEV_*/COACH_QA_*
toggle keys retired with their servers (#500, single COACH_MAIN, see
`arc42/03` §3).

The gate also pins the Coach MCP topology itself (`mcp` block of
opencode.jsonc, #500): exactly one COACH server, named COACH_MAIN, enabled,
and consuming the `coach:latest` promotion tag (#107) — a regression here is
invisible to every permission check while leaving the athlete with zero (or
duplicate) Coach servers.

The GITHUB_SECURITY server flags are pinned from the same parsed `mcp` object
(#252 / MADR-0011 C8 — machine-implemented here after the 2026-12-08 audit):
the server exists and is enabled, its binary basename is exactly
``github-mcp-server``, it carries exactly one ``--toolsets=`` argument whose
comma-split value as a SET equals code_security/secret_protection/dependabot
(set equality — a reordered value passes; extra, dropped or duplicate entries
fail), and it carries ``--read-only``. The exact-set pin subsumes C8's
``projects``/``discussions``/``all`` ban. `--read-only` is currently
redundant (all six v2.2.0 tools are read-only by construction) but becomes
load-bearing at the v2.3.0 pin bump, where upstream adds alert-write tools
(upstream #3887/#3888/#3889).

The OpenRouter MCP server key is pinned to `OPENROUTER` (#510): the key is
the `/mcps` display name and the tool namespace, and permission globs are
case-sensitive on Linux — a silent lowercase revert would re-open the
billing/spend namespace to five agents.

Usage: check_coach_exclusivity.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonc_utils import strip_jsonc

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)

# Governed namespaces: canonical permission patterns plus the only agent
# specs allowed to carry "allow" (#150 for COACH_*, #207/MADR-0009 for the
# Playwright browser MCP namespace, #252/MADR-0011 for the extended GitHub
# MCP namespaces, #311/MADR-0014 for the Projects v2 planning namespace,
# #365/MADR-0008 for the OpenRouter MCP and code-reviewer GitHub
# namespaces — audit finding D2).
NAMESPACE_POLICIES = {
    "COACH": {
        "keys": ("COACH_MAIN_*",),
        "allow_agents": frozenset({"coach.md"}),
        "provenance": "#150",
    },
    "BROWSER": {
        "keys": ("BROWSER_*",),
        "allow_agents": frozenset({"developer.md", "devops.md"}),
        "provenance": "#207 (MADR-0009)",
    },
    "GITHUB_SECURITY": {
        "keys": ("GITHUB_SECURITY_*",),
        "allow_agents": frozenset({"cyber-security.md"}),
        "provenance": "#252 (MADR-0011)",
    },
    # #365 (audit finding D2, MADR-0008): the OpenRouter MCP namespace is
    # @architect/@coach-only (model selection/evals) and the code-reviewer
    # GitHub namespace is @code-reviewer-only (SoD — approvals under the
    # separate @devfpittelo identity); every other agent denies both.
    "OPENROUTER": {
        "keys": ("OPENROUTER_*",),
        "allow_agents": frozenset({"architect.md", "coach.md"}),
        "provenance": "#365 (MADR-0008)",
    },
    "GITHUB_CODE_REVIEWER": {
        "keys": ("GITHUB_CODE_REVIEWER_*",),
        "allow_agents": frozenset({"code-reviewer.md"}),
        "provenance": "#365 (MADR-0008)",
    },
    # #539 (MADR-0035): the read-only Google Workspace vertical slice (Gmail,
    # Calendar, Drive — 7 read tools) is @architect-only. Raw Google content is
    # untrusted data and never leaves the architect turn (no propagation to
    # other agents, issues, PRs, commits or external services), so no other
    # agent — including the review/security identities — may hold the
    # namespace. The server contract itself is pinned by
    # check_google_workspace_contract.py.
    "GOOGLE_WORKSPACE": {
        "keys": ("GOOGLE_WORKSPACE_*",),
        "allow_agents": frozenset({"architect.md"}),
        "provenance": "#539 (MADR-0035)",
    },
}

# Governed partial-allow postures (#252, MADR-0011 C3):
# namespace -> agent file -> tool-level permission keys required verbatim
# inside an otherwise denied namespace. Both partial-allow postures retired
# with their servers (MADR-0022): the GITHUB_ACTIONS @developer read-only
# triage (#401) moved to the pinned gh CLI under the bash tiers gate
# (check_bash_permission_tiers.py — root deny tail + the @devops write
# carve-out), and the GITHUB_PROJECTS governed writes (#400) retired because
# the Projects v2 namespace is no longer served by any MCP server.
PARTIAL_ALLOW_POLICIES: dict[str, dict[str, dict[str, str]]] = {}

# Required tool-level DENY postures (#526, MADR-0022 addendum 2026-12-13):
# namespace -> agent file -> deny keys required verbatim, in this order, AFTER
# the namespace allow (last-match-wins). The reviewer server gains the `issues`
# toolset so @code-reviewer can read Acceptance Criteria independently, and the
# pinned v2.2.0 `issues` toolset ships four write-capable tools
# (issue_write / add_issue_comment / sub_issue_write / update_issue_comment) —
# all four must be denied at the tool level because process-wide `--read-only`
# would strip the mandatory PR review tools. Keys listed here are exempt from
# pattern drift for the designated agent only; anywhere else they are drift.
REQUIRED_DENY_POLICIES: dict[str, dict[str, tuple[str, ...]]] = {
    "GITHUB_CODE_REVIEWER": {
        "code-reviewer.md": (
            "GITHUB_CODE_REVIEWER_issue_write",
            "GITHUB_CODE_REVIEWER_add_issue_comment",
            "GITHUB_CODE_REVIEWER_sub_issue_write",
            "GITHUB_CODE_REVIEWER_update_issue_comment",
        ),
    },
}


def namespace_key_re(prefix: str) -> re.Pattern[str]:
    """Permission-key matcher for one namespace (pattern-drift detection)."""
    return re.compile(rf"^\s*({prefix}[A-Za-z0-9_]*\*?):\s*(allow|deny)\s*$")


def check_global_baseline(root: Path, failures: list[str]) -> None:
    """Every governed namespace is default-denied at the root permission level."""
    config = root / "opencode.jsonc"
    rel = config.relative_to(root)
    try:
        data = json.loads(strip_jsonc(config.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, OSError) as exc:
        failures.append(f"{rel}: unreadable or invalid JSONC ({exc})")
        return
    permission = data.get("permission")
    if not isinstance(permission, dict):
        failures.append(f"{rel}: missing root 'permission' object")
        return
    for namespace, policy in NAMESPACE_POLICIES.items():
        for key in policy["keys"]:
            if permission.get(key) != "deny":
                failures.append(
                    f"{rel}: permission '{key}' must be \"deny\" (global "
                    f"default-deny baseline, {policy['provenance']}); found "
                    f"{permission.get(key)!r}"
                )
        for key in permission:
            if key.startswith(namespace) and key not in policy["keys"]:
                failures.append(
                    f"{rel}: unexpected {namespace} permission key '{key}' — "
                    f"only {', '.join(policy['keys'])} are canonical (pattern "
                    f"drift, see #108)"
                )
    # #500: the Coach MCP topology is part of the invariant — a permission-only
    # gate cannot see an all-disabled or duplicated COACH server set.
    mcp = data.get("mcp")
    if not isinstance(mcp, dict):
        failures.append(f"{rel}: missing root 'mcp' object")
        return
    coach_servers = sorted(name for name in mcp if name.startswith("COACH"))
    if coach_servers != ["COACH_MAIN"]:
        failures.append(
            f"{rel}: mcp COACH server set must be exactly ['COACH_MAIN'] "
            f"(dev→qa→main toggle retired, #500); found {coach_servers}"
        )
    coach_main = mcp.get("COACH_MAIN")
    if isinstance(coach_main, dict):
        if coach_main.get("enabled") is not True:
            failures.append(
                f"{rel}: mcp 'COACH_MAIN' must be enabled: true — otherwise "
                f"the athlete has zero active Coach servers (#500)"
            )
        command = coach_main.get("command") or []
        if not any(
            isinstance(arg, str) and arg.endswith("coach:latest") for arg in command
        ):
            failures.append(
                f"{rel}: mcp 'COACH_MAIN' image ref must end in 'coach:latest' "
                f"(#107 image policy, #500); found {command!r}"
            )
    # #252/MADR-0011 C8: the GITHUB_SECURITY flag/toolset pin (2026-12-08
    # audit — the accepted ADR's flag-validation clause had no machine check).
    check_github_security_server(mcp, rel, failures)
    # #526: the reviewer server reads issues and denies every issue write.
    check_github_code_reviewer_server(mcp, rel, failures)
    # #510: the OpenRouter server key is the /mcps display name AND the tool
    # namespace — a lowercase revert silently stops matching the deny baseline.
    if "OPENROUTER" not in mcp:
        failures.append(
            f"{rel}: mcp 'OPENROUTER' server must exist — the key is the "
            f"/mcps display name and the tool namespace (#510); found "
            f"{sorted(mcp)}"
        )


# #252 / MADR-0011 C8 (2026-12-08 audit): the GITHUB_SECURITY server flags are
# part of the invariant. The exact toolset set subsumes C8's ban on the broad
# `projects`/`discussions`/`all` toolsets.
GITHUB_SECURITY_BINARY = "github-mcp-server"
GITHUB_SECURITY_TOOLSETS = frozenset(
    {"code_security", "secret_protection", "dependabot"}
)


def check_github_security_server(mcp: dict, rel: Path, failures: list[str]) -> None:
    """Pin the GITHUB_SECURITY command flags (#252 / MADR-0011 C8)."""
    server = mcp.get("GITHUB_SECURITY")
    if not isinstance(server, dict):
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' must exist (#252/MADR-0011 C8, "
            f"security-alert triage server; audit 2026-12-08)"
        )
        return
    if server.get("enabled") is not True:
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' must be enabled: true — otherwise "
            f"the security-alert surface is silently absent "
            f"(#252/MADR-0011 C8; audit 2026-12-08)"
        )
    command = server.get("command")
    if not isinstance(command, list):
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' command must be a list "
            f"(#252/MADR-0011 C8; audit 2026-12-08)"
        )
        return
    args = [arg for arg in command if isinstance(arg, str)]
    if not any(Path(arg).name == GITHUB_SECURITY_BINARY for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' command must invoke a binary named "
            f"'{GITHUB_SECURITY_BINARY}' (basename check — plain endswith "
            f"accepts look-alikes; #252/MADR-0011 C8; audit 2026-12-08); "
            f"found {command!r}"
        )
    toolsets = [arg for arg in args if arg.startswith("--toolsets=")]
    if len(toolsets) != 1:
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' must carry exactly one "
            f"'--toolsets=<csv>' argument (#252/MADR-0011 C8; audit "
            f"2026-12-08); found {toolsets!r}"
        )
    else:
        entries = toolsets[0].split("=", 1)[1].split(",")
        if sorted(entries) != sorted(GITHUB_SECURITY_TOOLSETS):
            failures.append(
                f"{rel}: mcp 'GITHUB_SECURITY' --toolsets must be exactly "
                f"{','.join(sorted(GITHUB_SECURITY_TOOLSETS))} (set equality; "
                f"no extra, dropped or duplicate entry — the set pin subsumes "
                f"the projects/discussions/all ban, #252/MADR-0011 C8; audit "
                f"2026-12-08); found {toolsets[0]!r}"
            )
    if "--read-only" not in args:
        failures.append(
            f"{rel}: mcp 'GITHUB_SECURITY' must carry '--read-only' "
            f"(#252/MADR-0011 C8 — load-bearing from the v2.3.0 pin, upstream "
            f"#3887/#3888/#3889; audit 2026-12-08); found {command!r}"
        )


# #526 / MADR-0022 addendum (2026-12-13): the reviewer server reads issues
# through the `issues` toolset, so its command flags are part of the invariant.
# Set equality (not string equality) keeps the CSV order free; the exact-set
# pin rejects any broadened or dropped toolset. `--read-only` is banned here
# (it would remove the mandatory PR review tools) and so is `--features` (an
# upstream feature flag can add tools outside the pinned enumeration).
GITHUB_CODE_REVIEWER_BINARY = "github-mcp-server"
GITHUB_CODE_REVIEWER_TOOLSETS = frozenset(
    {"context", "repos", "pull_requests", "issues"}
)


def check_github_code_reviewer_server(
    mcp: dict, rel: Path, failures: list[str]
) -> None:
    """Pin the GITHUB_CODE_REVIEWER command flags (#526)."""
    server = mcp.get("GITHUB_CODE_REVIEWER")
    if not isinstance(server, dict):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must exist (#526 — the "
            f"reviewer reads Acceptance Criteria through the `issues` toolset)"
        )
        return
    if server.get("enabled") is not True:
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must be enabled: true — "
            f"otherwise formal reviews and AC reads are silently absent (#526)"
        )
    command = server.get("command")
    if not isinstance(command, list):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' command must be a list (#526)"
        )
        return
    args = [arg for arg in command if isinstance(arg, str)]
    if not any(Path(arg).name == GITHUB_CODE_REVIEWER_BINARY for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' command must invoke a binary "
            f"named '{GITHUB_CODE_REVIEWER_BINARY}' (basename check, #526); "
            f"found {command!r}"
        )
    toolsets = [arg for arg in args if arg.startswith("--toolsets=")]
    if len(toolsets) != 1:
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must carry exactly one "
            f"'--toolsets=<csv>' argument (#526); found {toolsets!r}"
        )
    else:
        entries = toolsets[0].split("=", 1)[1].split(",")
        if sorted(entries) != sorted(GITHUB_CODE_REVIEWER_TOOLSETS):
            failures.append(
                f"{rel}: mcp 'GITHUB_CODE_REVIEWER' --toolsets must be exactly "
                f"{','.join(sorted(GITHUB_CODE_REVIEWER_TOOLSETS))} (set "
                f"equality; no extra, dropped or duplicate entry, #526); "
                f"found {toolsets[0]!r}"
            )
    if any(arg == "--read-only" or arg.startswith("--read-only=") for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must NOT carry '--read-only' "
            f"(process-wide read-only strips the mandatory PR review tools; "
            f"deny the four issue-write tools instead, #526); found {command!r}"
        )
    if any(arg == "--features" or arg.startswith("--features=") for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must NOT carry '--features' "
            f"(feature flags can add tools outside the pinned write-surface "
            f"enumeration, #526); found {command!r}"
        )


def agent_rules(agent: Path, key_re: re.Pattern[str]) -> dict[str, str]:
    """Namespace permission rules declared in an agent spec's YAML front-matter."""
    text = agent.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return {}
    rules: dict[str, str] = {}
    for line in match.group(1).splitlines():
        m = key_re.match(line)
        if m:
            rules[m.group(1)] = m.group(2)
    return rules


def agent_rule_sequence(agent: Path, key_re: re.Pattern[str]) -> list[tuple[str, str]]:
    """Namespace permission rules in file order (last-match-wins ordering)."""
    text = agent.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return []
    sequence: list[tuple[str, str]] = []
    for line in match.group(1).splitlines():
        m = key_re.match(line)
        if m:
            sequence.append((m.group(1), m.group(2)))
    return sequence


def check_required_denies(
    agent: Path,
    rel: Path,
    namespace: str,
    allow_key: str,
    required: tuple[str, ...],
    failures: list[str],
) -> None:
    """Required tool-level denies exist, after the namespace allow, in order (#526)."""
    sequence = agent_rule_sequence(agent, namespace_key_re(namespace))
    positions: dict[str, tuple[int, str]] = {}
    for index, (key, value) in enumerate(sequence):
        positions.setdefault(key, (index, value))
    allow_pos = positions[allow_key][0] if allow_key in positions else None
    previous = -1
    for key in required:
        if key not in positions:
            failures.append(
                f"{rel}: missing required tool-level deny '{key}' "
                f"(the reviewer `issues` toolset ships write-capable tools; "
                f"deny each one explicitly, #526)"
            )
            continue
        index, value = positions[key]
        if value != "deny":
            failures.append(
                f"{rel}: '{key}' must be 'deny' (#526 — every issue-write tool "
                f"of the reviewer `issues` toolset is denied); found '{value}'"
            )
            continue
        if allow_pos is None or index < allow_pos:
            failures.append(
                f"{rel}: '{key}' must appear after '{allow_key}: allow' "
                f"(fail-closed order, last-match-wins; #526)"
            )
            continue
        if index < previous:
            failures.append(
                f"{rel}: required deny order violated at '{key}' — the four "
                f"issue-write denies must appear in the order "
                f"{', '.join(required)} (#526)"
            )
            continue
        previous = index


def check_agent_specs(root: Path, failures: list[str]) -> None:
    """Explicit restatement everywhere; allow reserved to the whitelist agents."""
    agents_dir = root / "agents"
    agent_files = sorted(agents_dir.glob("*.md"))
    if not agent_files:
        failures.append(f"agents/: no agent specs found under {agents_dir}")
        return
    for agent in agent_files:
        rel = agent.relative_to(root)
        text = agent.read_text(encoding="utf-8")
        has_front_matter = bool(FRONT_MATTER_RE.match(text))
        for namespace, policy in NAMESPACE_POLICIES.items():
            rules = agent_rules(agent, namespace_key_re(namespace))
            if not rules and not has_front_matter:
                failures.append(f"{rel}: no YAML front-matter found")
            expected = "allow" if agent.name in policy["allow_agents"] else "deny"
            for key in policy["keys"]:
                if key not in rules:
                    failures.append(
                        f"{rel}: missing required permission key '{key}' "
                        f"(every agent must state its {namespace} posture "
                        f"explicitly, {policy['provenance']})"
                    )
                elif rules[key] != expected:
                    failures.append(
                        f"{rel}: '{key}' must be '{expected}' "
                        f"(namespace-exclusivity invariant, "
                        f"{policy['provenance']}); found '{rules[key]}'"
                    )
            # #252 (MADR-0011 C3): governed partial-allow posture — the
            # designated agent's tool-level keys are required verbatim and
            # exempt from pattern drift below; any other tool-level key is
            # drift, for the partial-allow agent and everyone else.
            partial = PARTIAL_ALLOW_POLICIES.get(namespace, {}).get(agent.name, {})
            for key, value in partial.items():
                if key not in rules:
                    failures.append(
                        f"{rel}: missing required partial-allow key '{key}' "
                        f"(governed partial-allow posture, "
                        f"{policy['provenance']})"
                    )
                elif rules[key] != value:
                    failures.append(
                        f"{rel}: '{key}' must be '{value}' "
                        f"(governed partial-allow posture, "
                        f"{policy['provenance']}); found '{rules[key]}'"
                    )
            # #526: governed required-DENY posture — the designated agent's
            # tool-level denies are required verbatim, ordered after the
            # namespace allow, and exempt from pattern drift below.
            required_denies = REQUIRED_DENY_POLICIES.get(namespace, {}).get(
                agent.name, ()
            )
            if required_denies:
                check_required_denies(
                    agent,
                    rel,
                    namespace,
                    policy["keys"][0],
                    required_denies,
                    failures,
                )
            for key in rules:
                if (
                    key not in policy["keys"]
                    and key not in partial
                    and key not in required_denies
                ):
                    failures.append(
                        f"{rel}: unexpected {namespace} permission key '{key}' "
                        f"— only {', '.join(policy['keys'])} are canonical "
                        f"(pattern drift, see #108)"
                    )


def main(argv: list[str]) -> int:
    root = (
        Path(argv[1]).resolve()
        if len(argv) > 1
        else Path(__file__).resolve().parents[2]
    )
    if not root.is_dir():
        print(f"error: REPO_ROOT is not a directory: {root}", file=sys.stderr)
        return 1
    failures: list[str] = []
    check_global_baseline(root, failures)
    check_agent_specs(root, failures)
    if failures:
        print(
            "FAIL check_coach_exclusivity: namespace-exclusivity invariant " "violated:"
        )
        for failure in failures:
            print(f"  {failure}")
        return 1
    agent_count = len(sorted((root / "agents").glob("*.md")))
    print(
        f"PASS check_coach_exclusivity: global default-deny baselines + "
        f"{agent_count} agent spec(s) verified — COACH_* is @coach-only "
        f"(#150, single COACH_MAIN server #500), BROWSER_* is "
        f"@developer/@devops-only (#207), "
        f"GITHUB_SECURITY_* is @cyber-security-only (#252, MADR-0011, server "
        f"flags/toolsets pinned per C8), "
        f"OPENROUTER_* is @architect/@coach-only and GITHUB_CODE_REVIEWER_* "
        f"is @code-reviewer-only (#365, MADR-0008; issues-read posture with the "
        f"four issue-write denies and flags pinned per #526); "
        f"GOOGLE_WORKSPACE_* is @architect-only (#539, MADR-0035); the "
        f"GITHUB_ACTIONS and GITHUB_PROJECTS namespaces retired with their "
        f"servers (MADR-0022, #401 / #400)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
