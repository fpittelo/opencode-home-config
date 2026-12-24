#!/usr/bin/env python3
"""Enforce the per-agent permission.skill allowlists + default-deny baseline (#650 AC4, MADR-0044).

Fail-closed checker for the skill-action ``permission.skill`` surface:

  1. Root ``opencode.jsonc`` ``permission.skill`` carries ``"*": "deny"``
     first and ``"HOSTINGER:*": "deny"`` last, carries zero wildcard allows
     (``*`` or ``?`` with ``allow``) and zero ``INTERVALS`` skill keys. Root
     default-deny means built-in subagents (``explore``, ``general``, ``task``)
     and any unconfigured persona inherit zero skills.
  2. Every ``agents/*.md`` ``permission.skill`` carries ``"*": deny`` first
     and ``"HOSTINGER:*": deny`` last, zero wildcard allows, zero ``INTERVALS``
     skill keys, and exact bidirectional parity with the pinned per-agent
     matrix below.
  3. Two-tier skill-name validation: every allowed skill name resolves either
     to an on-disk ``skills/<name>/SKILL.md`` (the same inventory Gate 4 pins)
     or to the pinned non-repo allowlist (``grilling`` external
     ``~/.agents/skills/`` per Admin Guide §3.3; ``opencode`` and ``report``
     OpenCode built-in skills). Any unknown or unpinned external skill (e.g.
     ``grill-me``) fails closed.
  4. Non-executing last-match-wins probes over the parsed root + agent rule
     sequence, reusing ``check_hostinger_mcp.evaluate`` (extending, not
     duplicating, Gate 25's Hostinger probe): the root-only layer denies every
     repo/external/HOSTINGER/unknown skill (built-in subagents inherit zero);
     ``@coach`` allows only ``coach``; ``openrouter-models`` and
     ``openrouter-benchmarks`` resolve ``allow`` only for ``@architect``;
     ``coach`` resolves ``deny`` for all six SCRUM agents; ``grill-me`` and
     ``unknown-skill`` resolve ``deny`` for every agent; and
     ``HOSTINGER:audit-hosting`` resolves ``deny`` for every agent.

Usage: check_skill_scoping.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from check_hostinger_mcp import evaluate
from jsonc_utils import strip_jsonc

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
SKILL_KEY = "skill"
STAR_KEY = "*"
HOSTINGER_SKILL_KEY = "HOSTINGER:*"
HOSTINGER_SKILL_PROBE = "HOSTINGER:audit-hosting"
ALLOW = "allow"
DENY = "deny"
ALL_AGENTS = (
    "architect",
    "coach",
    "code-reviewer",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)

# Pinned per-agent skill allowlist matrix (AC3, MADR-0044).
EXPECTED_AGENT_SKILLS: dict[str, frozenset[str]] = {
    "architect": frozenset(
        {
            "arc42-documentation",
            "docker-expert",
            "fastmcp-builder",
            "gcp-docs",
            "github-scrum-board",
            "grilling",
            "herdr",
            "home-governance",
            "madr-adr",
            "mermaid-diagrams",
            "opencode",
            "openrouter-benchmarks",
            "openrouter-models",
            "opentofu-iac",
            "release-automation",
            "report",
        }
    ),
    "coach": frozenset({"coach"}),
    "code-reviewer": frozenset(
        {
            "docker-expert",
            "fastmcp-builder",
            "github-scrum-board",
            "home-governance",
            "release-automation",
            "test-driven-development",
        }
    ),
    "cyber-security": frozenset(
        {
            "docker-expert",
            "fastmcp-builder",
            "home-governance",
            "test-driven-development",
        }
    ),
    "developer": frozenset(
        {
            "docker-expert",
            "fastmcp-builder",
            "github-scrum-board",
            "harness-engineering",
            "herdr",
            "home-governance",
            "test-driven-development",
        }
    ),
    "devops": frozenset(
        {
            "docker-expert",
            "gcp-docs",
            "github-scrum-board",
            "harness-engineering",
            "herdr",
            "home-governance",
            "opentofu-iac",
            "release-automation",
        }
    ),
    "scrum-master": frozenset(
        {
            "github-scrum-board",
            "home-governance",
            "release-automation",
        }
    ),
}

# Pinned non-repo skill allowlist with per-name provenance (AC4 tier 2).
NON_REPO_SKILLS: dict[str, str] = {
    # External ~/.agents/skills/ skill (Vercel skills CLI) — Admin Guide §3.3.
    "grilling": "external ~/.agents/skills/ (Admin Guide §3.3)",
    # OpenCode built-in skills shipped with the runtime, not in skills/.
    "opencode": "OpenCode built-in skill",
    "report": "OpenCode built-in skill",
}

UNKNOWN_SKILL_PROBES = ("grill-me", "unknown-skill")


class _NoDuplicateLoader(yaml.SafeLoader):
    """SafeLoader rejecting duplicate YAML mapping keys."""

    def construct_mapping(
        self, node: yaml.MappingNode, deep: bool = False
    ) -> dict[object, object]:
        seen: set[object] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.YAMLError(f"duplicate key {key!r}")
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_config(root: Path, failures: list[str]) -> dict[str, Any] | None:
    path = root / "opencode.jsonc"
    rel = path.relative_to(root)
    try:
        data = json.loads(strip_jsonc(path.read_text(encoding="utf-8")))
    except (json.JSONDecodeError, OSError) as exc:
        failures.append(f"{rel}: unreadable or invalid JSONC ({exc})")
        return None
    if not isinstance(data, dict):
        failures.append(f"{rel}: top-level config must be an object")
        return None
    return data


def check_root_permission(
    config: dict[str, Any], failures: list[str]
) -> dict[str, Any] | None:
    permission = config.get("permission")
    if not isinstance(permission, dict):
        failures.append("opencode.jsonc: missing root 'permission' object")
        return None
    check_skill_block(permission.get(SKILL_KEY), "opencode.jsonc", failures)
    return permission


def parse_agent_permission(
    path: Path, failures: list[str]
) -> dict[str, Any] | None:
    rel = path.relative_to(path.parents[1])
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        failures.append(f"{rel}: unreadable ({exc})")
        return None
    match = FRONT_MATTER_RE.match(text)
    if not match:
        failures.append(f"{rel}: missing YAML front-matter")
        return None
    try:
        front = yaml.load(match.group(1), Loader=_NoDuplicateLoader)
    except yaml.YAMLError as exc:
        failures.append(f"{rel}: invalid YAML front-matter ({exc})")
        return None
    if not isinstance(front, dict):
        failures.append(f"{rel}: front-matter must be a mapping")
        return None
    permission = front.get("permission")
    if not isinstance(permission, dict):
        failures.append(f"{rel}: missing 'permission' mapping")
        return None
    return permission


def check_skill_block(
    mapping: object, rel: str, failures: list[str]
) -> dict[str, str] | None:
    """Validate the ordered skill baseline rules of one permission.skill map."""
    if not isinstance(mapping, dict):
        failures.append(f"{rel}: missing 'skill' permission mapping")
        return None
    if not mapping:
        failures.append(f"{rel}: permission.skill must not be empty")
        return None
    skill: dict[str, str] = {}
    for key, value in mapping.items():
        if not isinstance(key, str) or not isinstance(value, str):
            failures.append(
                f"{rel}: permission.skill keys and effects must be strings"
            )
            return None
        if value not in (ALLOW, DENY):
            failures.append(
                f"{rel}: permission.skill entry '{key}' must be 'allow' or "
                f"'deny'; found {value!r}"
            )
            return None
        skill[key] = value
    keys = list(skill)
    if keys[0] != STAR_KEY or skill[STAR_KEY] != DENY:
        failures.append(
            f"{rel}: permission.skill must start with '\"*\": deny' "
            f"(default-deny baseline first); found {keys[0]!r}: "
            f"{skill[keys[0]]!r}"
        )
    if keys[-1] != HOSTINGER_SKILL_KEY or skill[HOSTINGER_SKILL_KEY] != DENY:
        failures.append(
            f"{rel}: permission.skill must end with '\"HOSTINGER:*\": deny' "
            f"(fail-closed last); found {keys[-1]!r}: {skill[keys[-1]]!r}"
        )
    for key, effect in skill.items():
        if ("*" in key or "?" in key) and effect == ALLOW:
            failures.append(
                f"{rel}: wildcard allow '{key}' is forbidden in "
                "permission.skill — no wildcard allow anywhere (fail-closed)"
            )
        if "INTERVALS" in key:
            failures.append(
                f"{rel}: unexpected INTERVALS skill rule '{key}' — no "
                "INTERVALS:* skills are advertised, so no INTERVALS skill key "
                "is allowed (MADR-0043)"
            )
    return skill


def check_agent_matrix(
    agent: str,
    rel: str,
    skill: dict[str, str],
    expected: frozenset[str],
    root: Path,
    failures: list[str],
) -> None:
    keys = list(skill)
    interior = keys[1:-1] if len(keys) >= 2 else []
    allowed = {key for key in interior if skill[key] == ALLOW}
    denied = sorted(key for key in interior if skill[key] == DENY)
    for name in sorted(expected - allowed):
        failures.append(
            f"{rel}: missing skill allow '{name}' — exact bidirectional "
            "parity with the pinned per-agent matrix (MADR-0044)"
        )
    for name in sorted(allowed - expected):
        failures.append(
            f"{rel}: unexpected skill allow '{name}' — allowlist drift from "
            "the pinned per-agent matrix (MADR-0044)"
        )
    for name in denied:
        failures.append(
            f"{rel}: unexpected skill deny '{name}' inside the allowlist — "
            "exact bidirectional parity with the pinned per-agent matrix "
            "(MADR-0044)"
        )
    for name in sorted(allowed):
        if (root / "skills" / name / "SKILL.md").is_file():
            continue
        if name in NON_REPO_SKILLS:
            continue
        failures.append(
            f"{rel}: allowed skill '{name}' does not resolve to an on-disk "
            "skills/<name>/SKILL.md nor to the pinned non-repo skill "
            f"allowlist {sorted(NON_REPO_SKILLS)} — unknown/unpinned skill "
            f"fails closed (MADR-0044; agent {agent})"
        )


def check_agents(
    root: Path,
    root_permission: dict[str, Any] | None,
    failures: list[str],
) -> dict[str, dict[str, Any]]:
    agents_dir = root / "agents"
    agent_files = sorted(agents_dir.glob("*.md"))
    if not agent_files:
        failures.append("agents/: no agent specs found")
        return {}
    present = {path.stem for path in agent_files}
    for name in sorted(set(ALL_AGENTS) - present):
        failures.append(f"agents/: missing agent spec '{name}.md'")
    for name in sorted(present - set(ALL_AGENTS)):
        failures.append(
            f"agents/{name}.md: unexpected agent spec — no pinned skill "
            "allowlist matrix row (fail-closed, MADR-0044)"
        )
    permissions: dict[str, dict[str, Any]] = {}
    for path in agent_files:
        rel = str(path.relative_to(root))
        permission = parse_agent_permission(path, failures)
        if permission is None:
            continue
        permissions[path.stem] = permission
        skill = check_skill_block(permission.get(SKILL_KEY), rel, failures)
        if skill is None:
            continue
        expected = EXPECTED_AGENT_SKILLS.get(path.stem)
        if expected is not None:
            check_agent_matrix(path.stem, rel, skill, expected, root, failures)
    if root_permission is not None:
        probe_permissions(root, root_permission, permissions, failures)
    return permissions


def probe_permissions(
    root: Path,
    root_permission: dict[str, Any],
    agent_permissions: dict[str, dict[str, Any]],
    failures: list[str],
) -> None:
    repo_skills = {
        path.parent.name for path in (root / "skills").glob("*/SKILL.md")
    }
    if not repo_skills:
        failures.append(
            "skills/: no on-disk skills/*/SKILL.md found — cannot validate "
            "skill-name resolution (fail-closed)"
        )
        return
    probe_names = sorted(
        repo_skills
        | set(NON_REPO_SKILLS)
        | set(UNKNOWN_SKILL_PROBES)
        | {HOSTINGER_SKILL_PROBE}
    )
    # Root-only probe: built-in subagents (explore, general, task) and any
    # unconfigured persona inherit the root layer only and must resolve deny.
    for name in probe_names:
        effect = evaluate([root_permission], "skill", name)
        if effect != DENY:
            failures.append(
                f"root-only probe (built-in subagents explore/general/task): "
                f"skill '{name}' resolved '{effect}', expected 'deny' "
                "(root default-deny baseline, MADR-0044)"
            )
    for agent in ALL_AGENTS:
        permission = agent_permissions.get(agent)
        if permission is None:
            continue
        expected_allowed = EXPECTED_AGENT_SKILLS[agent]
        layers = [root_permission, permission]
        for name in probe_names:
            actual = evaluate(layers, "skill", name)
            expected = ALLOW if name in expected_allowed else DENY
            if actual != expected:
                failures.append(
                    f"probe {agent}: skill '{name}' resolved '{actual}', "
                    f"expected '{expected}' (last-match-wins over root + "
                    "agent permission.skill, MADR-0044)"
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
    config = load_config(root, failures)
    root_permission: dict[str, Any] | None = None
    if config is not None:
        root_permission = check_root_permission(config, failures)
    check_agents(root, root_permission, failures)
    if failures:
        print("FAIL check_skill_scoping: skill-scoping invariant violated:")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(
        "PASS check_skill_scoping: root default-deny skill baseline "
        "('*' first, 'HOSTINGER:*' last) + 7 per-agent allowlists with exact "
        "bidirectional matrix parity, two-tier skill-name resolution and "
        "non-executing last-match-wins probes verified — #650/MADR-0044"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
