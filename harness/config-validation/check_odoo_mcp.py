#!/usr/bin/env python3
"""Enforce the offline/static Odoo 20 MCP invariants (#619, MADR-0040).

The official Odoo 20 MCP server (``<database_url>/mcp``) is configured
disabled-by-default and must stay fail-closed until the mandatory staged
activation completes. This Tier A checker enforces the repository-side part:

  1. Server configuration: exactly one V2 ``mcp.servers.ODOO`` remote entry,
     HTTPS env-placeholder endpoint ``{env:ODOO_DATABASE_URL}/mcp`` (no real
     domain committed), ``disabled: true``, ``codemode: false``, ``pool: false``,
     and the finite pinned timeout. Any custom OAuth/redirect/client field,
     static header/secret, local command/environment, or other extra field is
     rejected — no DCR, API-key, static-secret or bridge fallback exists in
     config. Legacy MCP entries are preserved and no legacy ``mcp.ODOO`` entry
     or second V2 server may exist.
  2. Permissions: root ``permission`` and every committed agent's legacy
     ``permission`` deny ``ODOO_*`` and explicitly deny the built-in MCP
     resource list/read actions for ODOO through the narrow nested resource
     form (``opencode_list_mcp_resources`` / ``opencode_read_mcp_resource``).
     No agent file may mix legacy ``permission`` with V2 ``permissions``.
  3. Deterministic wire-ID mapping: exact runtime wire IDs are discovered only
     through the operator-gated OAuth flow. The committed fixture starts with
     ``wire_ids_verified: false`` and null wire IDs; in that state any
     tool-level ``ODOO_<id>`` key is rejected (no invented IDs). Once operator
     discovery marks the fixture verified (all five default tools mapped), only
     ``@architect`` may carry exact ``ask`` rules for the Get Fields / Get
     Models wire IDs after the wildcard deny; no standing allow, no other agent
     grant, and last-match-wins resolution keeps unknown/write/navigation/
     Search/Read group/MCP-initial-context/Odoo resources denied everywhere.
  4. Documentation invariants: MADR-0040 is present (proposed until PO
     acceptance, and indexed only when accepted), and arc42 01/02/03 plus the
     Admin/User Guide carry the staged activation, controls, residuals and
     revocation/rollback runbook.

Wildcard and alias matching mirror the installed OpenCode v2.6.5
implementation: ``Wildcard.match`` (``*`` zero-or-more, ``?`` exactly one,
backslash→slash normalization, trailing `` *`` command semantics, case-sensitive
on Linux) and the exact legacy ``normalizeAction`` key aliases (``bash``→
``shell``, ``task``→``subagent``, ``write``/``patch``/``apply_patch``→``edit``;
glob keys are not aliased). Root-only static resolution probes verify root
permission ordering under the permissive base and are **not** a model of
restrictive shipped built-in base policies — shipped built-in behavior is
covered only by the separately recorded installed v2.6.5 12-agent resolver
probe, so no universal built-in claim is made.

Live OAuth metadata, Odoo account/ACL, credential-store contents and live
business-record checks are operator-only and never run in CI. This checker
performs no network access and reads no secrets.

Usage: check_odoo_mcp.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import yaml  # type: ignore[import-untyped]
from jsonc_utils import strip_jsonc

ODOO_NAME = "ODOO"
ODOO_URL = "{env:ODOO_DATABASE_URL}/mcp"
ODOO_TIMEOUT = {"startup": 30000, "catalog": 30000, "execution": 60000}
ODOO_ALLOWED_FIELDS = frozenset(
    {"type", "url", "disabled", "codemode", "pool", "timeout"}
)
ODOO_FORBIDDEN_FIELDS = frozenset(
    {"oauth", "headers", "command", "environment", "cwd", "protocol"}
)
FIXTURE_REL = Path("harness") / "config-validation" / "odoo-mcp-policy.json"
EXPECTED_TOOLS: tuple[tuple[str, bool, str], ...] = (
    ("AI Tool: Get Fields", True, "architect-ask-once"),
    ("AI Tool: Get Models", True, "architect-ask-once"),
    ("AI Tool: MCP Retrieve initial context", True, "deny"),
    ("AI Tool: Search", True, "deny"),
    ("AI Tool: Read group", True, "deny"),
)
EXPECTED_RESOURCE_DENIES: dict[str, dict[str, str]] = {
    "opencode_list_mcp_resources": {"ODOO": "deny"},
    "opencode_read_mcp_resource": {"ODOO:*": "deny"},
}
WIRE_ID_RE = re.compile(r"^ODOO_[A-Za-z0-9_-]+$")
FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)
MADR_NAME_RE = re.compile(r"^0040-[a-z0-9-]+\.md$")
MADR_STATUS_RE = re.compile(
    r"^- \*\*Status:\*\* (proposed|accepted)( \(superseded by MADR-\d{4}\))?$"
)
BASE_POLICY: tuple[tuple[str, str, str], ...] = (("*", "*", "allow"),)
LEGACY_ACTION_ALIASES = {
    "bash": "shell",
    "task": "subagent",
    "write": "edit",
    "patch": "edit",
    "apply_patch": "edit",
}
WILDCARD_REGEX_SPECIALS = frozenset(".+^${}()|[]\\")

DOC_REQUIREMENTS: dict[str, tuple[str, ...]] = {
    "docs/architecture/arc42/01-context-and-building-blocks.md": (
        "ODOO",
        "MADR-0040",
        "mcp.servers",
        "metadata-only",
        "legacy permission",
    ),
    "docs/architecture/arc42/02-runtime-and-delivery.md": (
        "ODOO",
        "MADR-0040",
        "staged activation",
        "disabled",
    ),
    "docs/architecture/arc42/03-cross-cutting-and-security.md": (
        "ODOO",
        "MADR-0040",
        "Medium",
        "server-instruction",
        "UNVERIFIED",
        "operator-enforced",
        "mcp-auth.json",
        "metadata-only",
    ),
    "docs/Admin-and-User-Guide.md": (
        "ODOO_DATABASE_URL",
        "https://opencode.ai/oauth/opencode/client.json",
        "DCR",
        "/mcps",
        "res.partner",
        "opencode mcp logout ODOO",
        "Available in MCP",
        "My Preferences",
        "metadata-only",
        "UNVERIFIED",
        "rollback",
        "revocation",
    ),
}
MADR_REQUIRED_TOKENS: tuple[str, ...] = (
    "CIMD",
    "DCR",
    "API key",
    "ODOO",
    "server-instruction",
    "UNVERIFIED",
    "operator-enforced",
    "rollback",
    "revocation",
    "2026-12-20",
)


def _load_config(root: Path, failures: list[str]) -> dict[str, object] | None:
    config = root / "opencode.jsonc"
    rel = config.relative_to(root)
    try:
        data = json.loads(strip_jsonc(config.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(f"{rel}: unreadable or invalid JSONC ({exc})")
        return None
    if not isinstance(data, dict):
        failures.append(f"{rel}: opencode.jsonc must be a JSON object")
        return None
    return data


def check_server_config(root: Path, failures: list[str]) -> None:
    """Pin mcp.servers.ODOO and its fail-closed fields (#619 AC1)."""
    config = root / "opencode.jsonc"
    rel = config.relative_to(root)
    data = _load_config(root, failures)
    if data is None:
        return
    mcp = data.get("mcp")
    if not isinstance(mcp, dict):
        failures.append(f"{rel}: missing root 'mcp' object")
        return
    for name in sorted(mcp):
        if name == "servers":
            continue
        if name.lower() == "odoo" or name.lower().startswith("odoo"):
            failures.append(
                f"{rel}: legacy mcp entry '{name}' must not exist — ODOO is "
                f"configured once under V2 mcp.servers (MADR-0040)"
            )
        if isinstance(mcp[name], dict):
            entry = mcp[name]
            if (
                entry.get("type") == "remote"
                and "odoo" in str(entry.get("url", "")).lower()
            ):
                failures.append(
                    f"{rel}: legacy mcp entry '{name}' points at an Odoo "
                    f"endpoint — only mcp.servers.ODOO may do so (MADR-0040)"
                )
    servers = mcp.get("servers")
    if not isinstance(servers, dict):
        failures.append(
            f"{rel}: missing V2 'mcp.servers' object for the ODOO remote "
            f"server (MADR-0040)"
        )
        return
    if sorted(servers) != [ODOO_NAME]:
        failures.append(
            f"{rel}: mcp.servers must contain exactly ['{ODOO_NAME}'] — no "
            f"other/migrated server may be introduced (MADR-0040); found "
            f"{sorted(servers)}"
        )
    server = servers.get(ODOO_NAME)
    if not isinstance(server, dict):
        failures.append(f"{rel}: mcp.servers.{ODOO_NAME} must be an object (MADR-0040)")
        return
    fields = set(server)
    extra = sorted(fields - ODOO_ALLOWED_FIELDS)
    for field in extra:
        if field in ODOO_FORBIDDEN_FIELDS:
            failures.append(
                f"{rel}: mcp.servers.{ODOO_NAME} must not carry '{field}' — "
                f"no custom OAuth/redirect, static secret/header, local "
                f"command or bridge fallback is permitted (MADR-0040)"
            )
        else:
            failures.append(
                f"{rel}: mcp.servers.{ODOO_NAME} has unexpected field "
                f"'{field}' (allowed: {sorted(ODOO_ALLOWED_FIELDS)})"
            )
    missing = sorted(ODOO_ALLOWED_FIELDS - fields)
    for field in missing:
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} is missing required field "
            f"'{field}' (MADR-0040)"
        )
    if server.get("type") != "remote":
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} type must be 'remote' "
            f"(Official Odoo 20 MCP over Streamable HTTP, MADR-0040); found "
            f"{server.get('type')!r}"
        )
    if server.get("url") != ODOO_URL:
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} url must be exactly "
            f"'{ODOO_URL}' — HTTPS database base URL from the HOME secrets "
            f"placeholder and no committed domain (MADR-0040); found "
            f"{server.get('url')!r}"
        )
    if server.get("disabled") is not True:
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} must be disabled: true until "
            f"the staged activation completes (MADR-0040); found "
            f"{server.get('disabled')!r}"
        )
    if server.get("codemode") is not False:
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} must set codemode: false "
            f"(MADR-0040); found {server.get('codemode')!r}"
        )
    if server.get("pool") is not False:
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} must set pool: false "
            f"(MADR-0040; remote default is true); found "
            f"{server.get('pool')!r}"
        )
    timeout = server.get("timeout")
    if not isinstance(timeout, dict):
        failures.append(
            f"{rel}: mcp.servers.{ODOO_NAME} timeout must be an object with "
            f"positive integer milliseconds (MADR-0040); found {timeout!r}"
        )
    else:
        if set(timeout) != set(ODOO_TIMEOUT):
            failures.append(
                f"{rel}: mcp.servers.{ODOO_NAME} timeout must have exactly "
                f"{sorted(ODOO_TIMEOUT)}; found {sorted(timeout)}"
            )
        for key, expected in ODOO_TIMEOUT.items():
            value = timeout.get(key)
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value != expected
            ):
                failures.append(
                    f"{rel}: mcp.servers.{ODOO_NAME} timeout.{key} must be "
                    f"the finite pinned {expected} ms (MADR-0040); found "
                    f"{value!r}"
                )


def check_resource_deny_map(
    permission: dict[str, object],
    action: str,
    resource: str,
    rel: Path,
    scope: str,
    failures: list[str],
) -> None:
    """Require a narrow nested legacy resource deny for ODOO (#619 AC4)."""
    value = permission.get(action)
    if not isinstance(value, dict):
        failures.append(
            f"{rel}: {scope} must deny '{action}' for ODOO via the legacy "
            f"nested resource map ({{'{resource}': 'deny'}}, MADR-0040); "
            f"found {value!r}"
        )
        return
    if value.get(resource) != "deny":
        failures.append(
            f"{rel}: {scope} '{action}' resource '{resource}' must be "
            f"'deny' (MADR-0040); found {value.get(resource)!r}"
        )
    for key, effect in value.items():
        if isinstance(key, str) and key.upper().startswith("ODOO"):
            if key != resource or effect != "deny":
                failures.append(
                    f"{rel}: {scope} '{action}' ODOO resource '{key}' must "
                    f"be exactly '{resource}': deny (MADR-0040); found "
                    f"{effect!r}"
                )


def check_root_permission(root: Path, failures: list[str]) -> dict[str, object] | None:
    """Root legacy permission: ODOO_* deny + narrow resource denies (#619 AC4)."""
    rel = root / "opencode.jsonc"
    data = _load_config(root, failures)
    if data is None:
        return None
    if "permissions" in data:
        failures.append(
            f"{rel.relative_to(root)}: root must not introduce V2 "
            f"'permissions' — ODOO rules stay on the legacy 'permission' "
            f"path as a narrow transitional measure (MADR-0040)"
        )
    permission = data.get("permission")
    if not isinstance(permission, dict):
        failures.append(f"{rel.relative_to(root)}: missing root 'permission' object")
        return None
    if permission.get("ODOO_*") != "deny":
        failures.append(
            f"{rel.relative_to(root)}: permission 'ODOO_*' must be \"deny\" "
            f"(global default-deny baseline, MADR-0040); found "
            f"{permission.get('ODOO_*')!r}"
        )
    for key in sorted(permission):
        if key.upper().startswith("ODOO") and key != "ODOO_*":
            failures.append(
                f"{rel.relative_to(root)}: unexpected root ODOO permission key "
                f"'{key}' — no tool-level ODOO key may be declared before "
                f"operator wire-ID verification (MADR-0040)"
            )
    for action, resource in (
        ("opencode_list_mcp_resources", "ODOO"),
        ("opencode_read_mcp_resource", "ODOO:*"),
    ):
        check_resource_deny_map(
            permission, action, resource, rel.relative_to(root), "root", failures
        )
    return permission


def load_policy_fixture(root: Path, failures: list[str]) -> dict[str, object] | None:
    """Load and validate the deterministic Odoo policy fixture (#619 AC4/AC9)."""
    path = root / FIXTURE_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(f"{FIXTURE_REL}: unreadable or invalid fixture ({exc})")
        return None
    if not isinstance(raw, dict):
        failures.append(f"{FIXTURE_REL}: fixture must be a JSON object")
        return None
    version = raw.get("opencode_version_probed")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        failures.append(
            f"{FIXTURE_REL}: 'opencode_version_probed' must be an X.Y.Z "
            f"string; found {version!r}"
        )
    verified = raw.get("wire_ids_verified")
    if not isinstance(verified, bool):
        failures.append(
            f"{FIXTURE_REL}: 'wire_ids_verified' must be a boolean; found "
            f"{verified!r}"
        )
        return None
    if raw.get("resource_denies") != EXPECTED_RESOURCE_DENIES:
        failures.append(
            f"{FIXTURE_REL}: 'resource_denies' must equal "
            f"{EXPECTED_RESOURCE_DENIES!r}; found {raw.get('resource_denies')!r}"
        )
    tools = raw.get("default_tools")
    if not isinstance(tools, list) or len(tools) != len(EXPECTED_TOOLS):
        failures.append(
            f"{FIXTURE_REL}: 'default_tools' must list the five Odoo default "
            f"tools; found {tools!r}"
        )
        return None
    by_name: dict[str, dict[str, object]] = {}
    for entry in tools:
        if not isinstance(entry, dict):
            failures.append(f"{FIXTURE_REL}: default_tools entries must be objects")
            return None
        if set(entry) != {
            "display_name",
            "readonly_hint",
            "disposition",
            "wire_id",
        }:
            failures.append(
                f"{FIXTURE_REL}: default_tools entry has unexpected fields "
                f"{sorted(entry)}"
            )
            return None
        name = entry.get("display_name")
        if not isinstance(name, str) or name not in {
            item[0] for item in EXPECTED_TOOLS
        }:
            failures.append(
                f"{FIXTURE_REL}: unexpected default tool display_name {name!r}"
            )
            return None
        if name in by_name:
            failures.append(
                f"{FIXTURE_REL}: duplicate default tool display_name {name!r}"
            )
            return None
        by_name[name] = entry
    expected_names = {item[0] for item in EXPECTED_TOOLS}
    if set(by_name) != expected_names:
        failures.append(
            f"{FIXTURE_REL}: default_tools must map all five documented "
            f"defaults; missing {sorted(expected_names - set(by_name))}"
        )
        return None
    wire_ids: list[str] = []
    for display_name, readonly_hint, disposition in EXPECTED_TOOLS:
        entry = by_name[display_name]
        if entry.get("readonly_hint") is not readonly_hint:
            failures.append(
                f"{FIXTURE_REL}: {display_name!r} readonly_hint must be "
                f"{readonly_hint} (Odoo suggested Readonly label)"
            )
        if entry.get("disposition") != disposition:
            failures.append(
                f"{FIXTURE_REL}: {display_name!r} disposition must be "
                f"'{disposition}' — Search/Read group/MCP Retrieve initial "
                f"context stay deny; only Get Fields/Get Models may be "
                f"architect-ask-once after verification; found "
                f"{entry.get('disposition')!r}"
            )
        wire_id = entry.get("wire_id")
        if not verified:
            if wire_id is not None:
                failures.append(
                    f"{FIXTURE_REL}: wire_id for {display_name!r} must be "
                    f"null while wire_ids_verified is false (no invented "
                    f"wire-level IDs); found {wire_id!r}"
                )
        else:
            if (
                not isinstance(wire_id, str)
                or not WIRE_ID_RE.fullmatch(wire_id)
                or wire_id == "ODOO_*"
            ):
                failures.append(
                    f"{FIXTURE_REL}: verified wire_id for {display_name!r} "
                    f"must be a concrete normalized ODOO_<tool> identifier "
                    f"(no wildcard); found {wire_id!r}"
                )
            else:
                wire_ids.append(wire_id)
    if verified and len(wire_ids) == len(EXPECTED_TOOLS):
        if len(set(wire_ids)) != len(wire_ids):
            failures.append(
                f"{FIXTURE_REL}: verified wire_id values must be unique; "
                f"found {wire_ids!r}"
            )
    return {
        "verified": verified,
        "tools": by_name,
    }


def _expand_rules(
    permission: dict[str, object],
) -> list[tuple[str, str, str]]:
    """Expand ALL ordered legacy permission entries (last-match-wins)."""
    rules: list[tuple[str, str, str]] = []
    for key, value in permission.items():
        if not isinstance(key, str):
            continue
        action = LEGACY_ACTION_ALIASES.get(key, key)
        if isinstance(value, str):
            rules.append((action, "*", value))
        elif isinstance(value, dict):
            for resource, effect in value.items():
                if isinstance(resource, str) and isinstance(effect, str):
                    rules.append((action, resource, effect))
    return rules


def _policy_probes(
    verified: bool,
    tools: dict[str, object],
    agent_name: str | None,
) -> list[tuple[str, str, str]]:
    """Representative probes for committed agents and root-only resolution."""
    probes = [
        ("ODOO_unknown_probe", "*", "deny"),
        ("ODOO_write_probe_create", "*", "deny"),
        ("ODOO_write_probe_update", "*", "deny"),
        ("ODOO_navigation_probe", "*", "deny"),
        ("opencode_list_mcp_resources", "ODOO", "deny"),
        ("opencode_read_mcp_resource", "ODOO:probe_resource", "deny"),
        ("opencode_read_mcp_resource", "ODOO:probe/resource", "deny"),
        ("opencode_list_mcp_resources", "OTHER", "allow"),
        ("opencode_read_mcp_resource", "OTHER:probe_resource", "allow"),
    ]
    if verified:
        for display_name, _readonly, disposition in EXPECTED_TOOLS:
            entry = tools[display_name]
            assert isinstance(entry, dict)
            wire_id = entry.get("wire_id")
            if isinstance(wire_id, str):
                expected = (
                    "ask"
                    if disposition == "architect-ask-once"
                    and agent_name == "architect.md"
                    else "deny"
                )
                probes.append((wire_id, "*", expected))
    return probes


def _matches(pattern: str, value: str) -> bool:
    """Port installed OpenCode v2.6.5 ``Wildcard.match`` semantics."""
    normalized = value.replace("\\", "/")
    escaped = "".join(
        f"\\{char}" if char in WILDCARD_REGEX_SPECIALS else char
        for char in pattern.replace("\\", "/")
    )
    escaped = escaped.replace("*", ".*").replace("?", ".")
    if escaped.endswith(" .*"):
        escaped = escaped[: -len(" .*")] + "( .*)?"
    return re.fullmatch(escaped, normalized, re.DOTALL) is not None


def resolve_permission(
    rules: list[tuple[str, str, str]], action: str, resource: str
) -> str:
    """Resolve action/resource by last-match-wins over ordered legacy rules."""
    resolved = "ask"
    for rule_action, rule_resource, effect in rules:
        if _matches(rule_action, action) and _matches(rule_resource, resource):
            resolved = effect
    return resolved


def check_agent_specs(
    root: Path,
    fixture: dict[str, object],
    root_permission: dict[str, object] | None,
    failures: list[str],
) -> None:
    """Every committed agent denies ODOO and resources; exact asks only after mapping."""
    agents_dir = root / "agents"
    agent_files = sorted(agents_dir.glob("*.md"))
    if not agent_files:
        failures.append(f"agents/: no agent specs found under {agents_dir}")
        return
    verified = bool(fixture.get("verified"))
    tools = fixture.get("tools")
    assert isinstance(tools, dict)
    ask_wire_ids: list[tuple[str, str]] = []
    wire_display: dict[str, str] = {}
    for display_name, _readonly, disposition in EXPECTED_TOOLS:
        entry = tools[display_name]
        assert isinstance(entry, dict)
        wire_id = entry.get("wire_id")
        if isinstance(wire_id, str):
            wire_display[wire_id] = display_name
            if disposition == "architect-ask-once":
                ask_wire_ids.append((wire_id, display_name))
    expected_architect_odoo = [("ODOO_*", "deny")] + [
        (wire_id, "ask") for wire_id, _ in ask_wire_ids
    ]
    if root_permission is not None:
        root_rules = [*BASE_POLICY, *_expand_rules(root_permission)]
        for action, resource, expected in _policy_probes(verified, tools, None):
            resolved = resolve_permission(root_rules, action, resource)
            if resolved != expected:
                failures.append(
                    f"root-only: resolved permission for action "
                    f"'{action}' resource '{resource}' must be '{expected}' "
                    f"(last-match-wins over all ordered root legacy rules "
                    f"under the permissive base, MADR-0040); got '{resolved}'"
                )
    for agent in agent_files:
        rel = agent.relative_to(root)
        text = agent.read_text(encoding="utf-8")
        match = FRONT_MATTER_RE.match(text)
        if not match:
            failures.append(f"{rel}: missing YAML front-matter")
            continue
        try:
            frontmatter = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            failures.append(f"{rel}: invalid YAML front-matter ({exc})")
            continue
        if not isinstance(frontmatter, dict):
            failures.append(f"{rel}: front-matter must be a mapping")
            continue
        if "permissions" in frontmatter:
            failures.append(
                f"{rel}: must not mix legacy 'permission' with V2 "
                f"'permissions' (MADR-0040 AC5); found V2 'permissions'"
            )
        permission = frontmatter.get("permission")
        if not isinstance(permission, dict):
            failures.append(f"{rel}: missing legacy 'permission' mapping")
            continue
        if permission.get("ODOO_*") != "deny":
            failures.append(
                f"{rel}: permission 'ODOO_*' must be \"deny\" "
                f"(every committed agent denies Odoo, MADR-0040); found "
                f"{permission.get('ODOO_*')!r}"
            )
        for action, resource in (
            ("opencode_list_mcp_resources", "ODOO"),
            ("opencode_read_mcp_resource", "ODOO:*"),
        ):
            check_resource_deny_map(
                permission, action, resource, rel, agent.name, failures
            )
        odoo_entries = [
            (key, value)
            for key, value in permission.items()
            if isinstance(key, str)
            and key.upper().startswith("ODOO")
            and isinstance(value, str)
        ]
        if not verified:
            for key, value in odoo_entries:
                if key != "ODOO_*":
                    failures.append(
                        f"{rel}: unexpected ODOO permission key '{key}' "
                        f"({value!r}) — exact wire IDs are not verified yet "
                        f"(wire_ids_verified: false; no invented IDs, "
                        f"MADR-0040)"
                    )
        elif agent.name == "architect.md":
            observed = [(key, value) for key, value in odoo_entries]
            if observed != expected_architect_odoo:
                first_key = observed[0][0] if observed else None
                if first_key != "ODOO_*" and any(
                    key in {wire for wire, _ in ask_wire_ids} for key, _ in observed
                ):
                    failures.append(
                        f"{rel}: ODOO rule order must put 'ODOO_*: deny' "
                        f"before the exact metadata ask rules (last-match-"
                        f"wins, MADR-0040); found {observed!r}"
                    )
                unexpected = [
                    (key, value)
                    for key, value in observed
                    if (key, value) not in expected_architect_odoo
                ]
                for key, value in unexpected:
                    display = wire_display.get(key, key)
                    failures.append(
                        f"{rel}: '{key}' ({display}) must not be '{value}' — "
                        f"only the exact verified Get Fields/Get Models wire "
                        f"IDs may be 'ask' after 'ODOO_*: deny' (MADR-0040); "
                        f"no allow rule is permitted"
                    )
                if not unexpected and len(observed) != len(expected_architect_odoo):
                    failures.append(
                        f"{rel}: ODOO rules must be exactly {expected_architect_odoo!r} "
                        f"(rule order after the wildcard deny, MADR-0040); "
                        f"found {observed!r}"
                    )
                elif len(observed) != len(expected_architect_odoo):
                    failures.append(
                        f"{rel}: missing exact verified Get Fields/Get Models "
                        f"ask rules after 'ODOO_*: deny' (MADR-0040); found "
                        f"{observed!r}"
                    )
        else:
            for key, value in odoo_entries:
                if key != "ODOO_*":
                    display = wire_display.get(key, key)
                    failures.append(
                        f"{rel}: '{key}' ({display}) must not be granted "
                        f"({value!r}) — only @architect may hold exact ask "
                        f"rules after verified mapping (MADR-0040)"
                    )
        if root_permission is not None:
            rules = [
                *BASE_POLICY,
                *_expand_rules(root_permission),
                *_expand_rules(permission),
            ]
            for action, resource, expected in _policy_probes(
                verified, tools, agent.name
            ):
                resolved = resolve_permission(rules, action, resource)
                if resolved != expected:
                    failures.append(
                        f"{rel}: resolved permission for action '{action}' "
                        f"resource '{resource}' must be '{expected}' "
                        f"(last-match-wins, MADR-0040); got '{resolved}'"
                    )


def check_docs(root: Path, failures: list[str]) -> None:
    """MADR-0040 + arc42 + Admin guide carry the Odoo controls (#619 AC8)."""
    adr_dir = root / "docs" / "adr"
    candidates = (
        sorted(p for p in adr_dir.glob("0040-*.md") if MADR_NAME_RE.fullmatch(p.name))
        if adr_dir.is_dir()
        else []
    )
    if len(candidates) != 1:
        failures.append(
            f"docs/adr: exactly one MADR-0040 file must exist (found "
            f"{[p.name for p in candidates]})"
        )
    else:
        adr_path = candidates[0]
        text = adr_path.read_text(encoding="utf-8")
        status_match = next(
            (
                m
                for line in text.splitlines()
                if (m := MADR_STATUS_RE.match(line)) is not None
            ),
            None,
        )
        status = status_match.group(1) if status_match else None
        if status is None:
            failures.append(
                f"docs/adr/{adr_path.name}: status must be proposed or "
                f"accepted (MADR-0040)"
            )
        for token in MADR_REQUIRED_TOKENS:
            if token not in text:
                failures.append(
                    f"docs/adr/{adr_path.name}: missing required Odoo "
                    f"decision/control token '{token}' (MADR-0040)"
                )
        index_path = adr_dir / "README.md"
        index_text = (
            index_path.read_text(encoding="utf-8") if index_path.is_file() else ""
        )
        indexed = adr_path.name in index_text
        if status == "proposed" and indexed:
            failures.append(
                "docs/adr/README.md: proposed MADR-0040 must not be indexed "
                "until Product Owner acceptance"
            )
        if status == "accepted" and not indexed:
            failures.append(
                "docs/adr/README.md: accepted MADR-0040 must be indexed in "
                "the single MADR index"
            )
    for rel_path, tokens in DOC_REQUIREMENTS.items():
        path = root / rel_path
        if not path.is_file():
            failures.append(f"{rel_path}: required Odoo documentation missing")
            continue
        text = path.read_text(encoding="utf-8")
        for token in tokens:
            if token not in text:
                failures.append(
                    f"{rel_path}: missing required Odoo documentation/control "
                    f"'{token}' (MADR-0040)"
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
    check_server_config(root, failures)
    root_permission = check_root_permission(root, failures)
    fixture = load_policy_fixture(root, failures)
    if fixture is not None:
        check_agent_specs(root, fixture, root_permission, failures)
    check_docs(root, failures)
    if failures:
        print("FAIL check_odoo_mcp: Odoo MCP online/static invariant violated:")
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(
        "PASS check_odoo_mcp: mcp.servers.ODOO disabled-by-default with "
        "pinned HTTPS env endpoint/timeouts, root+all-agent ODOO_* and "
        "resource denies, legacy-only permission path, unverified/verified "
        "wire-ID fail-closed policy, and MADR-0040/arc42/Admin docs checked"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
