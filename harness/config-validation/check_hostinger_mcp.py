#!/usr/bin/env python3
"""Enforce the Hostinger API MCP static invariants (#623 AC1/AC3/AC4/AC5, MADR-0041).

The Hostinger API MCP is a single enabled V2 hosted remote entry
(``mcp.servers.HOSTINGER``) with OAuth 2.1 at OpenCode V2 defaults and a
server-enforced 3-tier tool surface (7 tools, fixture SSOT):

  ======================  ======  ==========================
  Tool                    Class   Allowed to
  ======================  ======  ==========================
  search                  read    architect, cyber-security, devops
  execute-read            read    architect, cyber-security, devops
  multi-execute-read      read    architect, cyber-security, devops
  execute-write           write   devops
  multi-execute-write     write   devops
  execute-destructive     delete  nobody (explicit devops deny)
  multi-execute-destructive delete nobody (explicit devops deny)
  ======================  ======  ==========================

The checker is fail-closed and pins:

  1. Server entry: exactly ``HOSTINGER`` under ``mcp.servers`` — remote type,
     exact URL, enabled (no ``disabled``), ``codemode: false``,
     ``pool: false``, exact finite timeout; no ``oauth``/``headers``/
     ``command``/``environment``/API key; no ``HOSTINGER`` legacy top-level
     mcp key; no ``HOSTINGER_API_TOKEN`` text in opencode.jsonc or agents/*.md.
  2. Fixture: ``hostinger-mcp-tool-classification.json`` is the 7-tool SSOT
     with class read/write/delete (unknown disposition deny); duplicate JSON
     keys fail and every fixture tool is classified exactly once.
  3. Root permission: ``HOSTINGER_*: deny`` baseline, resource denies
     (``opencode_list_mcp_resources``/``opencode_read_mcp_resource``) and the
     ``skill`` namespace deny for ``HOSTINGER:*``; no tool-level rule, no
     wildcard allow.
  4. Per-agent exact sets vs fixture: ``architect``/``cyber-security`` allow
     exactly the read-tier IDs; ``devops`` allows the read+write-tier IDs and
     explicitly denies the delete-tier IDs after the allows; the four other
     committed agents have no allows; every agent carries the deny baseline,
     the resource denies and the skill deny; every rule name exists in the
     fixture (unknown rule names fail closed).
  5. Non-executing permission-engine probe (pure last-match-wins evaluation
     over the parsed root + agent rule sequence, no tool call): every agent
     resolves each of the 7 tool IDs, an unknown tool name and a Hostinger
     skill ID to the expected allow/deny.

Usage: check_hostinger_mcp.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml

from jsonc_utils import strip_jsonc

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
SERVER_NAME = "HOSTINGER"
EXPECTED_URL = "https://mcp.hostinger.com"
EXPECTED_SERVER_KEYS = frozenset({"type", "url", "codemode", "pool", "timeout"})
EXPECTED_TIMEOUT = {"startup": 30000, "catalog": 30000, "execution": 60000}
FIXTURE_REL = (
    Path("harness") / "config-validation" / "hostinger-mcp-tool-classification.json"
)
EXPECTED_TOOL_CLASSES = {
    "search": "read",
    "execute-read": "read",
    "multi-execute-read": "read",
    "execute-write": "write",
    "multi-execute-write": "write",
    "execute-destructive": "delete",
    "multi-execute-destructive": "delete",
}
CLASSES = ("read", "write", "delete")
READ_AGENTS = frozenset({"architect", "cyber-security"})
READ_WRITE_AGENTS = frozenset({"devops"})
ALL_AGENTS = (
    "architect",
    "coach",
    "code-reviewer",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)
RESOURCE_DENIES = (
    ("opencode_list_mcp_resources", "HOSTINGER"),
    ("opencode_read_mcp_resource", "HOSTINGER:*"),
    ("skill", "HOSTINGER:*"),
)
UNKNOWN_TOOL_PROBE = "HOSTINGER_unknown_tool"
SKILL_PROBE_ID = "HOSTINGER:audit-hosting"
# OpenCode v2 default agent base policy (opencode.ai/docs/permissions).
BASE_POLICY = (
    ("*", "*", "allow"),
    ("read", "*.env", "ask"),
    ("read", "*.env.*", "ask"),
    ("read", "*.env.example", "allow"),
)


class _DuplicateKeyError(ValueError):
    """Raised when a JSON fixture repeats a key (last value would win silently)."""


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


def no_duplicate_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(f"duplicate fixture key '{key}'")
        result[key] = value
    return result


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


def check_server_entry(config: dict[str, Any], failures: list[str]) -> None:
    mcp = config.get("mcp")
    if not isinstance(mcp, dict):
        failures.append("opencode.jsonc: missing 'mcp' object")
        return
    if SERVER_NAME in mcp:
        failures.append(
            f"opencode.jsonc: legacy mcp.{SERVER_NAME} key is forbidden — "
            f"HOSTINGER must live only under mcp.servers.{SERVER_NAME}"
        )
    servers = mcp.get("servers")
    if not isinstance(servers, dict):
        failures.append(
            "opencode.jsonc: mcp.servers must be an object containing exactly "
            "the HOSTINGER server entry"
        )
        return
    if set(servers) != {SERVER_NAME}:
        failures.append(
            f"opencode.jsonc: mcp.servers must contain exactly '{SERVER_NAME}'; "
            f"found {sorted(servers)}"
        )
        return
    entry = servers.get(SERVER_NAME)
    if not isinstance(entry, dict):
        failures.append("opencode.jsonc: mcp.servers.HOSTINGER must be an object")
        return
    extra = sorted(set(entry) - EXPECTED_SERVER_KEYS)
    if extra:
        failures.append(
            "opencode.jsonc: mcp.servers.HOSTINGER carries forbidden key(s) "
            f"{extra} — OAuth defaults only (no oauth/headers/command/"
            "environment/API key/disabled)"
        )
    missing = sorted(EXPECTED_SERVER_KEYS - set(entry))
    if missing:
        failures.append(
            f"opencode.jsonc: mcp.servers.HOSTINGER missing key(s) {missing}"
        )
    if entry.get("type") != "remote":
        failures.append(
            f"opencode.jsonc: mcp.servers.HOSTINGER type must be 'remote'; "
            f"found {entry.get('type')!r}"
        )
    if entry.get("url") != EXPECTED_URL:
        failures.append(
            f"opencode.jsonc: mcp.servers.HOSTINGER url must be exactly "
            f"'{EXPECTED_URL}'; found {entry.get('url')!r}"
        )
    if entry.get("codemode") is not False:
        failures.append(
            "opencode.jsonc: mcp.servers.HOSTINGER codemode must be false "
            "(direct tools)"
        )
    if entry.get("pool") is not False:
        failures.append("opencode.jsonc: mcp.servers.HOSTINGER pool must be false")
    if entry.get("timeout") != EXPECTED_TIMEOUT:
        failures.append(
            "opencode.jsonc: mcp.servers.HOSTINGER timeout must be exactly "
            f"{EXPECTED_TIMEOUT}; found {entry.get('timeout')!r}"
        )


def check_no_token_text(root: Path, failures: list[str]) -> None:
    paths = [root / "opencode.jsonc", *sorted((root / "agents").glob("*.md"))]
    for path in paths:
        rel = path.relative_to(root)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            failures.append(f"{rel}: unreadable ({exc})")
            continue
        if "HOSTINGER_API_TOKEN" in text:
            failures.append(
                f"{rel}: 'HOSTINGER_API_TOKEN' is forbidden — a Hostinger API "
                "token bypasses OAuth (MADR-0041)"
            )


def load_fixture(root: Path, failures: list[str]) -> dict[str, str] | None:
    path = root / FIXTURE_REL
    rel = path.relative_to(root)
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_pairs
        )
    except _DuplicateKeyError as exc:
        failures.append(f"{rel}: {exc}")
        return None
    except (json.JSONDecodeError, OSError) as exc:
        failures.append(f"{rel}: unreadable or invalid JSON ({exc})")
        return None
    if not isinstance(raw, dict):
        failures.append(f"{rel}: fixture must be a JSON object")
        return None
    if raw.get("server") != SERVER_NAME:
        failures.append(f"{rel}: fixture 'server' must be '{SERVER_NAME}'")
    if raw.get("unknown_disposition") != "deny":
        failures.append(
            f"{rel}: fixture 'unknown_disposition' must be 'deny' (fail-closed)"
        )
    tools = raw.get("tools")
    if not isinstance(tools, dict) or not tools:
        failures.append(f"{rel}: fixture 'tools' must be a non-empty object")
        return None
    for tool, tool_class in tools.items():
        if not isinstance(tool, str) or not tool:
            failures.append(f"{rel}: fixture has an invalid tool name")
            return None
        if tool_class not in CLASSES:
            failures.append(
                f"{rel}: tool '{tool}' class must be one of {CLASSES}; "
                f"found {tool_class!r} (unrecognised ⇒ delete/deny)"
            )
            return None
    missing = sorted(set(EXPECTED_TOOL_CLASSES) - set(tools))
    if missing:
        failures.append(
            f"{rel}: missing hosted tool classification(s) {missing} "
            "(uncovered/gap tool)"
        )
    extra = sorted(set(tools) - set(EXPECTED_TOOL_CLASSES))
    if extra:
        failures.append(
            f"{rel}: unclassified/unknown fixture tool(s) {extra} — the hosted "
            "server exposes exactly the 7 verified tools"
        )
    for tool, expected_class in EXPECTED_TOOL_CLASSES.items():
        if tool in tools and tools[tool] != expected_class:
            failures.append(
                f"{rel}: tool '{tool}' class must be '{expected_class}' "
                f"(server-enforced risk tier); found {tools[tool]!r}"
            )
    return {k: v for k, v in tools.items() if v in CLASSES}


def expand_rules(permission: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Expand a legacy nested permission map into ordered (action, resource, effect)."""
    rules: list[tuple[str, str, str]] = []
    for key, value in permission.items():
        if not isinstance(key, str):
            continue
        if isinstance(value, str):
            rules.append((key, "*", value))
        elif isinstance(value, dict):
            for resource, effect in value.items():
                if isinstance(resource, str) and isinstance(effect, str):
                    rules.append((key, resource, effect))
    return rules


def glob_match(pattern: str, value: str) -> bool:
    """Whole-value wildcard matching: '*' any chars (incl. '/'), '?' one char."""
    regex = "".join(
        ".*" if char == "*" else "." if char == "?" else re.escape(char)
        for char in pattern
    )
    return re.fullmatch(regex, value) is not None


def evaluate(
    layers: list[dict[str, Any]], action: str, resource: str
) -> str:
    """Last-match-wins permission resolution over base + root + agent rules."""
    effect = "ask"
    for rule_action, rule_resource, rule_effect in BASE_POLICY:
        if glob_match(rule_action, action) and glob_match(rule_resource, resource):
            effect = rule_effect
    for layer in layers:
        for rule_action, rule_resource, rule_effect in expand_rules(layer):
            if glob_match(rule_action, action) and glob_match(
                rule_resource, resource
            ):
                effect = rule_effect
    return effect


def wildcard_allows(permission: dict[str, Any], prefix: str = "") -> list[str]:
    found: list[str] = []
    for key, value in permission.items():
        if not isinstance(key, str):
            continue
        path = f"{prefix}{key}"
        if "HOSTINGER" in key and ("*" in key or "?" in key) and value == "allow":
            found.append(path)
        if isinstance(value, dict):
            found.extend(wildcard_allows(value, prefix=f"{path}."))
    return found


def check_resource_denies(
    permission: dict[str, Any], rel: str, failures: list[str]
) -> None:
    for action, resource in RESOURCE_DENIES:
        mapping = permission.get(action)
        if not isinstance(mapping, dict):
            failures.append(
                f"{rel}: missing '{action}' deny for '{resource}' "
                "(required HOSTINGER resource/skill deny)"
            )
            continue
        value = mapping.get(resource)
        if value != "deny":
            failures.append(
                f"{rel}: '{action}' must deny '{resource}' (required HOSTINGER "
                f"resource/skill deny); found {value!r}"
            )
        for key, effect in mapping.items():
            if isinstance(key, str) and "HOSTINGER" in key and effect != "deny":
                failures.append(
                    f"{rel}: '{action}' entry '{key}' must be 'deny' — no "
                    f"HOSTINGER {action} allow (fail-closed)"
                )


def check_root_permission(
    config: dict[str, Any], failures: list[str]
) -> dict[str, Any] | None:
    permission = config.get("permission")
    if not isinstance(permission, dict):
        failures.append("opencode.jsonc: missing root 'permission' object")
        return None
    if permission.get("HOSTINGER_*") != "deny":
        failures.append(
            "opencode.jsonc: root permission must carry 'HOSTINGER_*: deny' "
            f"(found {permission.get('HOSTINGER_*')!r})"
        )
    for key in permission:
        if isinstance(key, str) and "HOSTINGER" in key and key != "HOSTINGER_*":
            failures.append(
                f"opencode.jsonc: root permission must not carry HOSTINGER "
                f"rule '{key}' — tool-level rules belong in agent specs"
            )
    for path in wildcard_allows(permission):
        failures.append(
            f"opencode.jsonc: wildcard allow '{path}' is forbidden — no "
            "wildcard HOSTINGER allow anywhere (fail-closed)"
        )
    check_resource_denies(permission, "opencode.jsonc", failures)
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


def expected_agent_sets(
    agent_name: str, tools: dict[str, str]
) -> tuple[set[str], set[str]]:
    read_tools = {tool for tool, cls in tools.items() if cls == "read"}
    write_tools = {tool for tool, cls in tools.items() if cls == "write"}
    delete_tools = {tool for tool, cls in tools.items() if cls == "delete"}
    if agent_name in READ_AGENTS:
        return read_tools, set()
    if agent_name in READ_WRITE_AGENTS:
        return read_tools | write_tools, delete_tools
    return set(), set()


def check_agent_rules(
    agent_name: str,
    rel: str,
    permission: dict[str, Any],
    tools: dict[str, str],
    failures: list[str],
) -> None:
    if permission.get("HOSTINGER_*") != "deny":
        failures.append(
            f"{rel}: must carry 'HOSTINGER_*: deny' (found "
            f"{permission.get('HOSTINGER_*')!r})"
        )
    for path in wildcard_allows(permission):
        failures.append(
            f"{rel}: wildcard allow '{path}' is forbidden — no wildcard "
            "HOSTINGER allow anywhere (fail-closed)"
        )
    check_resource_denies(permission, rel, failures)

    tool_rules: list[tuple[int, str, str, str]] = []
    for index, (key, value) in enumerate(permission.items()):
        if not isinstance(key, str) or "HOSTINGER" not in key:
            continue
        if key == "HOSTINGER_*" or key in {
            action for action, _resource in RESOURCE_DENIES
        }:
            continue
        if not key.startswith("HOSTINGER_"):
            failures.append(
                f"{rel}: unknown HOSTINGER permission key '{key}' — not in "
                f"the fixture ({FIXTURE_REL})"
            )
            continue
        tool = key[len("HOSTINGER_") :]
        if tool not in tools:
            failures.append(
                f"{rel}: unknown HOSTINGER rule name '{key}' — tool '{tool}' "
                f"is not in the fixture ({FIXTURE_REL}; unknown rule names fail "
                "closed)"
            )
            continue
        if value not in ("allow", "deny"):
            failures.append(
                f"{rel}: '{key}' effect must be 'allow' or 'deny' (fail-closed); "
                f"found {value!r}"
            )
            continue
        tool_rules.append((index, key, tool, value))

    expected_allow, expected_deny = expected_agent_sets(agent_name, tools)
    actual_allow = {tool for _i, _k, tool, v in tool_rules if v == "allow"}
    actual_deny = {tool for _i, _k, tool, v in tool_rules if v == "deny"}

    for tool in sorted(expected_allow - actual_allow):
        tool_class = tools[tool]
        failures.append(
            f"{rel}: missing allow for fixture-classified {tool_class}-tier "
            f"tool 'HOSTINGER_{tool}' (gap/uncovered tool — exact per-agent "
            "set vs fixture)"
        )
    for tool in sorted(actual_allow - expected_allow):
        tool_class = tools.get(tool, "unknown")
        failures.append(
            f"{rel}: 'HOSTINGER_{tool}' must be 'deny' — an allow for a "
            f"{tool_class}-tier tool outside this agent's tier set is "
            "forbidden (MADR-0041; found 'allow')"
        )
    for tool in sorted(expected_deny - actual_deny):
        failures.append(
            f"{rel}: missing explicit deny for delete-tier tool "
            f"'HOSTINGER_{tool}' (every delete action is forbidden)"
        )
    for tool in sorted(actual_deny - expected_deny):
        failures.append(
            f"{rel}: unexpected explicit deny for 'HOSTINGER_{tool}' — exact "
            "per-agent rule set vs fixture (baseline HOSTINGER_*: deny covers "
            "non-allowed tools)"
        )

    if agent_name in READ_WRITE_AGENTS and expected_deny:
        allow_positions = [
            i for i, _k, _t, v in tool_rules if v == "allow"
        ]
        deny_positions = [
            (i, key)
            for i, key, _t, v in tool_rules
            if v == "deny" and _t in expected_deny
        ]
        if allow_positions and deny_positions:
            latest_allow = max(allow_positions)
            for position, key in deny_positions:
                if position < latest_allow:
                    failures.append(
                        f"{rel}: destructive-tier deny '{key}' must be ordered "
                        "AFTER all allows (last-match-wins order; MADR-0041)"
                    )


def probe_permissions(
    root_permission: dict[str, Any],
    agent_permissions: dict[str, dict[str, Any]],
    tools: dict[str, str],
    failures: list[str],
) -> None:
    for agent_name, permission in agent_permissions.items():
        layers = [root_permission, permission]
        allowed_classes: set[str] = set()
        if agent_name in READ_AGENTS:
            allowed_classes = {"read"}
        elif agent_name in READ_WRITE_AGENTS:
            allowed_classes = {"read", "write"}
        for tool, tool_class in tools.items():
            tool_id = f"HOSTINGER_{tool}"
            expected = "allow" if tool_class in allowed_classes else "deny"
            actual = evaluate(layers, tool_id, "*")
            if actual != expected:
                failures.append(
                    f"probe {agent_name}: tool '{tool_id}' ({tool_class}) "
                    f"resolved '{actual}', expected '{expected}'"
                )
        actual = evaluate(layers, UNKNOWN_TOOL_PROBE, "*")
        if actual != "deny":
            failures.append(
                f"probe {agent_name}: unknown tool '{UNKNOWN_TOOL_PROBE}' "
                f"resolved '{actual}', expected 'deny' (fail-closed)"
            )
        actual = evaluate(layers, "skill", SKILL_PROBE_ID)
        if actual != "deny":
            failures.append(
                f"probe {agent_name}: skill '{SKILL_PROBE_ID}' resolved "
                f"'{actual}', expected 'deny' (HOSTINGER:* skill deny)"
            )


def check_agents(
    root: Path,
    root_permission: dict[str, Any] | None,
    tools: dict[str, str] | None,
    failures: list[str],
) -> None:
    agent_files = sorted((root / "agents").glob("*.md"))
    if not agent_files:
        failures.append("agents/: no agent specs found")
        return
    names = {path.stem for path in agent_files}
    missing = sorted(set(ALL_AGENTS) - names)
    if missing:
        failures.append(f"agents/: missing agent spec(s) {missing}")
    permissions: dict[str, dict[str, Any]] = {}
    for path in agent_files:
        permission = parse_agent_permission(path, failures)
        if permission is None:
            continue
        rel = str(path.relative_to(root))
        if tools is not None:
            check_agent_rules(path.stem, rel, permission, tools, failures)
        permissions[path.stem] = permission
    if root_permission is not None and tools is not None:
        probe_permissions(root_permission, permissions, tools, failures)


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
    check_no_token_text(root, failures)
    root_permission: dict[str, Any] | None = None
    if config is not None:
        check_server_entry(config, failures)
        root_permission = check_root_permission(config, failures)
    tools = load_fixture(root, failures)
    check_agents(root, root_permission, tools, failures)
    if failures:
        print("FAIL check_hostinger_mcp: Hostinger MCP invariant violated:")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(
        "PASS check_hostinger_mcp: single hosted remote HOSTINGER entry "
        "(OAuth defaults + hardening pins), no HOSTINGER_API_TOKEN, root/agent "
        "deny baseline + resource/skill denies, exact per-agent tier sets "
        "bound to the 7-tool fixture, and last-match-wins probes verified — "
        "#623/MADR-0041"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
