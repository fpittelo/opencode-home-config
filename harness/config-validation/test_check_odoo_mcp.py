#!/usr/bin/env python3
"""Regression tests for check_odoo_mcp.py (#619, MADR-0040).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker enforces the offline/static Odoo 20 MCP invariants:

  * one disabled-by-default V2 ``mcp.servers.ODOO`` remote entry with the
    HTTPS env-placeholder endpoint, ``codemode: false``, ``pool: false`` and a
    finite pinned timeout; no custom OAuth/redirect/client/header/command or
    local bridge fields;
  * root and every committed agent deny ``ODOO_*`` and explicitly deny the
    built-in MCP resource list/read actions for ODOO, using the legacy
    ``permission`` map only (no V2 ``permissions`` mixture);
  * exact runtime wire IDs are NOT invented: with the committed fixture in its
    unverified state no tool-level ODOO key may exist; once operator discovery
    marks the fixture verified, only @architect may hold exact ``ask`` rules for
    the two metadata tools after the wildcard deny, and resolution keeps
    Search/Read group/writes/unknown/resources denied everywhere;
  * docs invariants (MADR-0040 proposed/unindexed until accepted, arc42 01/02/
    03 and the Admin/User Guide carry the required controls and residuals).

Root-only static resolution fixtures verify root permission ordering under a
permissive base; they do **not** model restrictive shipped built-in base
policies (covered only by the recorded installed v2.6.5 12-agent probe).
Wildcard/alias semantics mirror the installed v2.6.5 ``Wildcard.match`` and
``normalizeAction`` exact-key behavior (``?`` matches one character, resource
backslash normalization, trailing shell `` *`` rule, and exact legacy aliases).

Synthetic wire IDs used by the verified-fixture cases are test-only names
(``ODOO_fixture_*``) and are never claimed as real Odoo identifiers.

Run:
    python3 harness/config-validation/test_check_odoo_mcp.py
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

SCRIPT = Path(__file__).resolve().parent / "check_odoo_mcp.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_odoo_mcp as gate  # noqa: E402

FIXTURE_REL = Path("harness") / "config-validation" / "odoo-mcp-policy.json"
AGENT_FILES = (
    "architect.md",
    "coach.md",
    "code-reviewer.md",
    "cyber-security.md",
    "developer.md",
    "devops.md",
    "scrum-master.md",
)
VALID_URL = "{env:ODOO_DATABASE_URL}/mcp"
VALID_TIMEOUT = {"startup": 30000, "catalog": 30000, "execution": 60000}
VALID_SERVER = {
    "type": "remote",
    "url": VALID_URL,
    "disabled": True,
    "codemode": False,
    "pool": False,
    "timeout": dict(VALID_TIMEOUT),
}
DEFAULT_PERMISSION_LINES = (
    "  GITHUB_*: deny",
    "  ODOO_*: deny",
    "  opencode_list_mcp_resources:",
    "    ODOO: deny",
    "  opencode_read_mcp_resource:",
    '    "ODOO:*": deny',
)
VALID_TOOLS = (
    (
        "AI Tool: Get Fields",
        True,
        "architect-ask-once",
    ),
    (
        "AI Tool: Get Models",
        True,
        "architect-ask-once",
    ),
    (
        "AI Tool: MCP Retrieve initial context",
        True,
        "deny",
    ),
    (
        "AI Tool: Search",
        True,
        "deny",
    ),
    (
        "AI Tool: Read group",
        True,
        "deny",
    ),
)
VALID_RESOURCE_DENIES = {
    "opencode_list_mcp_resources": {"ODOO": "deny"},
    "opencode_read_mcp_resource": {"ODOO:*": "deny"},
}
SYNTHETIC_WIRE_IDS = (
    "ODOO_fixture_get_fields",
    "ODOO_fixture_get_models",
    "ODOO_fixture_initial_context",
    "ODOO_fixture_search",
    "ODOO_fixture_read_group",
)

VALID_DOCS = {
    "docs/adr/0040-configure-odoo-20-mcp.md": (
        "# MADR-0040: Configure the official Odoo 20 MCP server\n\n"
        "- **Status:** proposed\n"
        "- **Date:** 2026-12-20\n"
        "- **Deciders:** @fpittelo, @architect, @cyber-security\n\n"
        "## Context\n"
        "Official Odoo 20 MCP server ODOO; CIMD; DCR off; API key rejected; "
        "UNVERIFIED metadata; verification date 2026-12-20.\n\n"
        "## Decision Drivers\n"
        "- Minimal diff.\n\n"
        "## Considered Options\n"
        "### Option 1: official remote server\n"
        "### Option 2: bridge\n\n"
        "## Decision Outcome\n"
        "Official remote server\n\n"
        "## Consequences\n"
        "- **Negative:** Medium server-instruction residual; "
        "operator-enforced drift/model controls; rollback; revocation; "
        "UNVERIFIED.\n"
    ),
    "docs/architecture/arc42/01-context-and-building-blocks.md": (
        "ODOO mcp.servers MADR-0040 metadata-only legacy permission "
        "staged disabled\n"
    ),
    "docs/architecture/arc42/02-runtime-and-delivery.md": (
        "ODOO MADR-0040 staged activation disabled enable\n"
    ),
    "docs/architecture/arc42/03-cross-cutting-and-security.md": (
        "ODOO MADR-0040 Medium server-instruction residual UNVERIFIED "
        "operator-enforced mcp-auth.json metadata-only\n"
    ),
    "docs/Admin-and-User-Guide.md": (
        "ODOO ODOO_DATABASE_URL https://opencode.ai/oauth/opencode/client.json "
        "DCR /mcps res.partner opencode mcp logout ODOO Available in MCP "
        "My Preferences metadata-only UNVERIFIED rollback revocation\n"
    ),
    "docs/adr/README.md": "# MADR index\n",
}


def valid_config() -> dict[str, Any]:
    """Minimal valid opencode.jsonc object with mixed legacy + V2 servers."""
    return {
        "permission": copy.deepcopy(VALID_RESOURCE_DENIES) | {"ODOO_*": "deny"},
        "mcp": {
            "OPENROUTER": {
                "type": "remote",
                "url": "https://mcp.openrouter.ai/mcp",
                "enabled": True,
            },
            "servers": {"ODOO": copy.deepcopy(VALID_SERVER)},
        },
    }


def valid_fixture(wire_ids_verified: bool = False) -> dict[str, Any]:
    tools = []
    for index, (display_name, readonly, disposition) in enumerate(VALID_TOOLS):
        tools.append(
            {
                "display_name": display_name,
                "readonly_hint": readonly,
                "disposition": disposition,
                "wire_id": (SYNTHETIC_WIRE_IDS[index] if wire_ids_verified else None),
            }
        )
    return {
        "opencode_version_probed": "2.6.5",
        "wire_ids_verified": wire_ids_verified,
        "resource_denies": copy.deepcopy(VALID_RESOURCE_DENIES),
        "default_tools": tools,
    }


def make_agent(
    permission_lines: tuple[str, ...] | None = None,
    use_v2: bool = False,
) -> str:
    if permission_lines is None:
        permission_lines = DEFAULT_PERMISSION_LINES
    lines = [
        "---",
        'description: "Test agent"',
        "mode: primary",
        'model: "openrouter/mistralai/mistral-5-flash"',
        "temperature: 0.1",
        "permission:",
        *permission_lines,
    ]
    if use_v2:
        lines.extend(["permissions:", "  - action: '*'"])
    lines.extend(["---", "", "# Test agent", ""])
    return "\n".join(lines)


def make_verified_architect_lines() -> tuple[str, ...]:
    return (
        "  GITHUB_*: deny",
        "  ODOO_*: deny",
        f"  {SYNTHETIC_WIRE_IDS[0]}: ask",
        f"  {SYNTHETIC_WIRE_IDS[1]}: ask",
        "  opencode_list_mcp_resources:",
        "    ODOO: deny",
        "  opencode_read_mcp_resource:",
        '    "ODOO:*": deny',
    )


def write_repo(
    root: Path,
    *,
    config: dict[str, Any] | None = None,
    fixture: dict[str, Any] | None = None,
    agent_overrides: dict[str, str] | None = None,
    docs: dict[str, str] | None = None,
    raw_config: str | None = None,
) -> None:
    if raw_config is not None:
        (root / "opencode.jsonc").write_text(raw_config, encoding="utf-8")
    else:
        (root / "opencode.jsonc").write_text(
            json.dumps(config if config is not None else valid_config(), indent=2),
            encoding="utf-8",
        )
    fixture_path = root / FIXTURE_REL
    fixture_path.parent.mkdir(parents=True, exist_ok=True)
    fixture_path.write_text(
        json.dumps(fixture if fixture is not None else valid_fixture(), indent=2),
        encoding="utf-8",
    )
    agents_dir = root / "agents"
    agents_dir.mkdir(exist_ok=True)
    overrides = agent_overrides or {}
    for agent_file in AGENT_FILES:
        text = overrides.get(agent_file, make_agent())
        (agents_dir / agent_file).write_text(text, encoding="utf-8")
    for extra_name, extra_text in overrides.items():
        if extra_name not in AGENT_FILES:
            (agents_dir / extra_name).write_text(extra_text, encoding="utf-8")
    for rel_path, text in (docs if docs is not None else VALID_DOCS).items():
        path = root / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


class OdooCheckerTestCase(unittest.TestCase):
    def check_bad(
        self,
        *,
        config: dict[str, Any] | None = None,
        fixture: dict[str, Any] | None = None,
        agent_overrides: dict[str, str] | None = None,
        docs: dict[str, str] | None = None,
        raw_config: str | None = None,
        expected: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_repo(
                root,
                config=config,
                fixture=fixture,
                agent_overrides=agent_overrides,
                docs=docs,
                raw_config=raw_config,
            )
            result = run_checker(root)
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        if expected is not None:
            self.assertIn(expected, result.stdout + result.stderr)
        return result

    def check_good(
        self,
        *,
        config: dict[str, Any] | None = None,
        fixture: dict[str, Any] | None = None,
        agent_overrides: dict[str, str] | None = None,
        docs: dict[str, str] | None = None,
        raw_config: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_repo(
                root,
                config=config,
                fixture=fixture,
                agent_overrides=agent_overrides,
                docs=docs,
                raw_config=raw_config,
            )
            result = run_checker(root)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result


class PositiveControlTest(OdooCheckerTestCase):
    def test_valid_unverified_tree_passes(self) -> None:
        result = self.check_good()
        self.assertIn("PASS check_odoo_mcp", result.stdout)

    def test_real_repository_passes(self) -> None:
        result = run_checker(REPO_ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("PASS check_odoo_mcp", result.stdout)


class ServerConfigTest(OdooCheckerTestCase):
    def test_missing_servers_block_fails(self) -> None:
        config = valid_config()
        del config["mcp"]["servers"]
        self.check_bad(config=config, expected="servers")

    def test_missing_odoo_entry_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"] = {}
        self.check_bad(config=config, expected="ODOO")

    def test_second_v2_server_fails(self) -> None:
        config = valid_config()
        servers = config["mcp"]["servers"]
        servers["OTHER"] = copy.deepcopy(VALID_SERVER)
        self.check_bad(config=config, expected="exactly")

    def test_legacy_odoo_entry_fails(self) -> None:
        config = valid_config()
        config["mcp"]["ODOO"] = copy.deepcopy(VALID_SERVER)
        self.check_bad(config=config, expected="legacy")

    def test_wrong_transport_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["type"] = "local"
        self.check_bad(config=config, expected="remote")

    def test_hardcoded_endpoint_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["url"] = "https://example.invalid/mcp"
        self.check_bad(config=config, expected="ODOO_DATABASE_URL")

    def test_http_endpoint_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["url"] = "http://{env:ODOO_DATABASE_URL}/mcp"
        self.check_bad(config=config, expected="ODOO_DATABASE_URL")

    def test_missing_mcp_path_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["url"] = "{env:ODOO_DATABASE_URL}"
        self.check_bad(config=config, expected="ODOO_DATABASE_URL")

    def test_enabled_by_default_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["disabled"] = False
        self.check_bad(config=config, expected="disabled")

    def test_missing_disabled_fails(self) -> None:
        config = valid_config()
        del config["mcp"]["servers"]["ODOO"]["disabled"]
        self.check_bad(config=config, expected="disabled")

    def test_codemode_true_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["codemode"] = True
        self.check_bad(config=config, expected="codemode")

    def test_missing_codemode_fails(self) -> None:
        config = valid_config()
        del config["mcp"]["servers"]["ODOO"]["codemode"]
        self.check_bad(config=config, expected="codemode")

    def test_pool_true_fails(self) -> None:
        config = valid_config()
        config["mcp"]["servers"]["ODOO"]["pool"] = True
        self.check_bad(config=config, expected="pool")

    def test_missing_pool_fails(self) -> None:
        config = valid_config()
        del config["mcp"]["servers"]["ODOO"]["pool"]
        self.check_bad(config=config, expected="pool")

    def test_timeout_variants_fail(self) -> None:
        variants = [
            None,
            {},
            {"startup": 0, "catalog": 30000, "execution": 60000},
            {"startup": -1, "catalog": 30000, "execution": 60000},
            {"startup": True, "catalog": 30000, "execution": 60000},
            {"startup": 30000, "catalog": 30000},
            {"startup": 30000, "catalog": 30000, "execution": 60000, "extra": 1},
            {"startup": 30000, "catalog": 30000, "execution": 30000},
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                config = valid_config()
                if variant is None:
                    del config["mcp"]["servers"]["ODOO"]["timeout"]
                else:
                    config["mcp"]["servers"]["ODOO"]["timeout"] = variant
                self.check_bad(config=config, expected="timeout")

    def test_forbidden_oauth_and_secret_fields_fail(self) -> None:
        variants = [
            {"oauth": False},
            {"oauth": {"redirect_uri": "http://127.0.0.1:1/callback"}},
            {"oauth": {"client_id": "x"}},
            {"headers": {"Authorization": "Bearer {env:KEY}"}},
            {"environment": {"KEY": "{env:KEY}"}},
            {"command": ["npx", "-y", "mcp-remote"]},
            {"cwd": "."},
            {"protocol": "legacy"},
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                config = valid_config()
                config["mcp"]["servers"]["ODOO"].update(variant)
                self.check_bad(config=config, expected="ODOO")

    def test_invalid_jsonc_fails(self) -> None:
        self.check_bad(raw_config="{not json", expected="JSONC")

    def test_root_v2_permissions_mix_fails(self) -> None:
        config = valid_config()
        config["permissions"] = []
        self.check_bad(config=config, expected="permissions")


class PermissionPolicyTest(OdooCheckerTestCase):
    def test_root_missing_odoo_deny_fails(self) -> None:
        config = valid_config()
        del config["permission"]["ODOO_*"]
        self.check_bad(config=config, expected="ODOO_*")

    def test_root_odoo_allow_or_ask_fails(self) -> None:
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                config = valid_config()
                config["permission"]["ODOO_*"] = effect
                self.check_bad(config=config, expected="ODOO_*")

    def test_root_unmapped_odoo_tool_key_fails(self) -> None:
        config = valid_config()
        config["permission"]["ODOO_invented_tool"] = "ask"
        self.check_bad(config=config, expected="ODOO_invented_tool")

    def test_missing_root_resource_denies_fail(self) -> None:
        for action in VALID_RESOURCE_DENIES:
            with self.subTest(action=action):
                config = valid_config()
                del config["permission"][action]
                self.check_bad(config=config, expected=action)

    def test_broad_string_resource_deny_fails(self) -> None:
        config = valid_config()
        config["permission"]["opencode_list_mcp_resources"] = "deny"
        self.check_bad(config=config, expected="opencode_list_mcp_resources")

    def test_agent_missing_odoo_deny_fails(self) -> None:
        bad_agent = make_agent(
            (
                "  GITHUB_*: deny",
                "  opencode_list_mcp_resources:",
                "    ODOO: deny",
                "  opencode_read_mcp_resource:",
                '    "ODOO:*": deny',
            )
        )
        self.check_bad(
            agent_overrides={"developer.md": bad_agent},
            expected="ODOO_*",
        )

    def test_agent_odoo_allow_or_ask_fails(self) -> None:
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                lines = tuple(
                    line.replace("ODOO_*: deny", f"ODOO_*: {effect}")
                    for line in DEFAULT_PERMISSION_LINES
                )
                self.check_bad(
                    agent_overrides={"devops.md": make_agent(lines)},
                    expected="ODOO_*",
                )

    def test_agent_unmapped_odoo_key_fails(self) -> None:
        bad_agent = make_agent(
            DEFAULT_PERMISSION_LINES + ("  ODOO_invented_tool: ask",)
        )
        self.check_bad(
            agent_overrides={"architect.md": bad_agent},
            expected="ODOO_invented_tool",
        )

    def test_agent_missing_resource_deny_fails(self) -> None:
        bad_agent = make_agent(
            (
                "  GITHUB_*: deny",
                "  ODOO_*: deny",
                "  opencode_read_mcp_resource:",
                '    "ODOO:*": deny',
            )
        )
        self.check_bad(
            agent_overrides={"coach.md": bad_agent},
            expected="opencode_list_mcp_resources",
        )

    def test_v2_permissions_in_agent_fails(self) -> None:
        self.check_bad(
            agent_overrides={"architect.md": make_agent(use_v2=True)},
            expected="permissions",
        )

    def test_extra_agent_file_without_odoo_rules_fails(self) -> None:
        self.check_bad(
            agent_overrides={"extra.md": make_agent(("  GITHUB_*: deny",))},
            expected="extra.md",
        )

    def test_root_only_later_wildcard_override_fails(self) -> None:
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                config = valid_config()
                config["permission"]["*"] = effect
                self.check_bad(config=config, expected="root-only")

    def test_root_only_later_action_glob_override_fails(self) -> None:
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                config = valid_config()
                config["permission"]["opencode_*"] = effect
                self.check_bad(config=config, expected="root-only")

    def test_root_only_question_mark_action_override_fails(self) -> None:
        variants = (
            "opencode_list_mcp_resource?",
            "opencode_read_mcp_resourc?",
            "?DOO_*",
        )
        for pattern in variants:
            for effect in ("allow", "ask"):
                with self.subTest(pattern=pattern, effect=effect):
                    config = valid_config()
                    config["permission"][pattern] = effect
                    self.check_bad(config=config, expected="root-only")

    def test_root_only_question_mark_resource_override_fails(self) -> None:
        config = valid_config()
        config["permission"]["opencode_list_mcp_resources"]["?DO?"] = "allow"
        self.check_bad(config=config, expected="root-only")
        config = valid_config()
        config["permission"]["opencode_read_mcp_resource"][
            "?DOO:probe_resourc?"
        ] = "ask"
        self.check_bad(config=config, expected="root-only")
        config = valid_config()
        config["permission"]["opencode_read_mcp_resource"][
            "?DOO:probe\\resource"
        ] = "allow"
        self.check_bad(config=config, expected="root-only")

    def test_root_only_nonmatching_question_mark_override_passes(self) -> None:
        self.check_good(
            config={
                **valid_config(),
                "permission": {
                    **valid_config()["permission"],
                    "opencode_list_mcp_resource??": "allow",
                    "?DOO_fixture_get_field??": "ask",
                },
            }
        )

    def test_agent_later_wildcard_override_fails(self) -> None:
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                lines = DEFAULT_PERMISSION_LINES + (f'  "*": {effect}',)
                self.check_bad(
                    agent_overrides={"developer.md": make_agent(lines)},
                    expected="resolved permission",
                )

    def test_agent_later_action_glob_override_fails(self) -> None:
        lines = DEFAULT_PERMISSION_LINES + ('  "opencode_*": "ask"',)
        self.check_bad(
            agent_overrides={"devops.md": make_agent(lines)},
            expected="resolved permission",
        )

    def test_agent_question_mark_action_override_fails(self) -> None:
        for pattern in (
            "opencode_list_mcp_resource?",
            "opencode_read_mcp_resourc?",
            "?DOO_*",
        ):
            for effect in ("allow", "ask"):
                with self.subTest(pattern=pattern, effect=effect):
                    lines = DEFAULT_PERMISSION_LINES + (f'  "{pattern}": {effect}',)
                    self.check_bad(
                        agent_overrides={"developer.md": make_agent(lines)},
                        expected="resolved permission",
                    )

    def test_agent_question_mark_resource_override_fails(self) -> None:
        lines = (
            "  GITHUB_*: deny",
            "  ODOO_*: deny",
            "  opencode_list_mcp_resources:",
            "    ODOO: deny",
            '    "?DO?": allow',
            "  opencode_read_mcp_resource:",
            '    "ODOO:*": deny',
            '    "?DOO:probe\\resource": allow',
        )
        self.check_bad(
            agent_overrides={"devops.md": make_agent(lines)},
            expected="resolved permission",
        )


class AliasAndWildcardSemanticsTest(unittest.TestCase):
    def test_question_mark_matches_exactly_one_character(self) -> None:
        self.assertTrue(
            gate._matches("opencode_list_mcp_resource?", "opencode_list_mcp_resources")
        )
        self.assertFalse(
            gate._matches("opencode_list_mcp_resource?", "opencode_list_mcp_resource")
        )
        self.assertFalse(
            gate._matches(
                "opencode_list_mcp_resource?",
                "opencode_list_mcp_resourcesx",
            )
        )
        self.assertTrue(gate._matches("ODO?_probe", "ODOO_probe"))
        self.assertFalse(gate._matches("ODO?_probe", "ODO_probe"))

    def test_resource_normalization_and_trailing_command_wildcard(self) -> None:
        self.assertTrue(gate._matches("a\\b\\?", "a/b/c"))
        self.assertFalse(gate._matches("a\\b\\?", "a/b/cd"))
        self.assertTrue(gate._matches("git status *", "git status"))
        self.assertTrue(gate._matches("git status *", "git status --short"))
        self.assertFalse(gate._matches("git status *", "git statuses"))

    def test_exact_legacy_aliases_map_to_upstream_actions(self) -> None:
        for legacy, action in (
            ("bash", "shell"),
            ("task", "subagent"),
            ("write", "edit"),
            ("patch", "edit"),
            ("apply_patch", "edit"),
        ):
            with self.subTest(alias=legacy):
                self.assertEqual(
                    gate._expand_rules({legacy: "deny"}),
                    [(action, "*", "deny")],
                )
                rules = [
                    *gate.BASE_POLICY,
                    *gate._expand_rules({legacy: "deny"}),
                ]
                self.assertEqual(gate.resolve_permission(rules, action, "*"), "deny")

    def test_alias_base_root_agent_ordering(self) -> None:
        for legacy in ("write", "patch", "apply_patch"):
            with self.subTest(alias=legacy):
                rules = [
                    *gate.BASE_POLICY,
                    *gate._expand_rules({"edit": "allow"}),
                    *gate._expand_rules({legacy: "deny"}),
                ]
                self.assertEqual(
                    gate.resolve_permission(rules, "edit", "/tmp/x"), "deny"
                )
                rules = [
                    *gate.BASE_POLICY,
                    *gate._expand_rules({"edit": "deny"}),
                    *gate._expand_rules({legacy: "allow"}),
                ]
                self.assertEqual(
                    gate.resolve_permission(rules, "edit", "/tmp/x"), "allow"
                )
        rules = [
            *gate.BASE_POLICY,
            *gate._expand_rules({"bash": "deny", "task": "ask"}),
        ]
        self.assertEqual(gate.resolve_permission(rules, "shell", "git status"), "deny")
        self.assertEqual(gate.resolve_permission(rules, "subagent", "planner"), "ask")
        rules = [
            *gate.BASE_POLICY,
            *gate._expand_rules({"bash": "deny"}),
            *gate._expand_rules({"task": "deny"}),
            *gate._expand_rules({"bash": "allow", "task": "allow"}),
        ]
        self.assertEqual(gate.resolve_permission(rules, "shell", "git status"), "allow")
        self.assertEqual(gate.resolve_permission(rules, "subagent", "planner"), "allow")

    def test_glob_keys_are_not_prefix_aliases(self) -> None:
        self.assertEqual(
            gate._expand_rules({"write_*": "deny", "bash*": "allow"}),
            [("write_*", "*", "deny"), ("bash*", "*", "allow")],
        )
        rules = [
            *gate.BASE_POLICY,
            *gate._expand_rules({"write_*": "deny", "bash*": "deny"}),
        ]
        self.assertEqual(gate.resolve_permission(rules, "edit", "/tmp/x"), "allow")
        self.assertEqual(gate.resolve_permission(rules, "shell", "git status"), "allow")

    def test_question_mark_order_override_resolution(self) -> None:
        rules = [
            *gate.BASE_POLICY,
            *gate._expand_rules(
                {"ODOO_*": "deny", "opencode_list_mcp_resource?": "allow"}
            ),
        ]
        self.assertEqual(
            gate.resolve_permission(rules, "opencode_list_mcp_resources", "ODOO"),
            "allow",
        )
        rules = [
            *gate.BASE_POLICY,
            *gate._expand_rules({"ODOO_*": "deny", "?DOO_*": "ask"}),
        ]
        self.assertEqual(
            gate.resolve_permission(rules, "ODOO_unknown_probe", "*"), "ask"
        )


class VerifiedMappingTest(OdooCheckerTestCase):
    def setup_verified(
        self,
    ) -> tuple[dict[str, object], dict[str, object], dict[str, str]]:
        config = valid_config()
        fixture = valid_fixture(wire_ids_verified=True)
        agents = {"architect.md": make_agent(make_verified_architect_lines())}
        return config, fixture, agents

    def test_verified_fixture_without_architect_asks_fails(self) -> None:
        _, fixture, _ = self.setup_verified()
        self.check_bad(fixture=fixture, expected="architect.md")

    def test_verified_fixture_with_architect_asks_passes(self) -> None:
        config, fixture, agents = self.setup_verified()
        result = self.check_good(config=config, fixture=fixture, agent_overrides=agents)
        self.assertIn("PASS check_odoo_mcp", result.stdout)

    def test_unverified_fixture_with_architect_ask_fails(self) -> None:
        config, _, agents = self.setup_verified()
        self.check_bad(
            config=config,
            fixture=valid_fixture(wire_ids_verified=False),
            agent_overrides=agents,
            expected="wire",
        )

    def test_verified_architect_later_wildcard_override_fails(self) -> None:
        config, fixture, agents = self.setup_verified()
        for effect in ("allow", "ask"):
            with self.subTest(effect=effect):
                lines = make_verified_architect_lines() + (f'  "*": {effect}',)
                agents["architect.md"] = make_agent(lines)
                self.check_bad(
                    config=config,
                    fixture=fixture,
                    agent_overrides=agents,
                    expected="resolved permission",
                )

    def test_verified_architect_question_mark_override_fails(self) -> None:
        config, fixture, agents = self.setup_verified()
        cases = (
            ("?DOO_fixture_get_field?", "allow"),
            ("?DOO_fixture_get_model?", "allow"),
            ("?DOO_fixture_search", "ask"),
        )
        for pattern, effect in cases:
            with self.subTest(pattern=pattern, effect=effect):
                lines = make_verified_architect_lines() + (f'  "{pattern}": {effect}',)
                agents["architect.md"] = make_agent(lines)
                self.check_bad(
                    config=config,
                    fixture=fixture,
                    agent_overrides=agents,
                    expected="resolved permission",
                )

    def test_architect_ask_before_wildcard_deny_fails(self) -> None:
        config, fixture, _ = self.setup_verified()
        lines = (
            "  GITHUB_*: deny",
            f"  {SYNTHETIC_WIRE_IDS[0]}: ask",
            f"  {SYNTHETIC_WIRE_IDS[1]}: ask",
            "  ODOO_*: deny",
            "  opencode_list_mcp_resources:",
            "    ODOO: deny",
            "  opencode_read_mcp_resource:",
            '    "ODOO:*": deny',
        )
        self.check_bad(
            config=config,
            fixture=fixture,
            agent_overrides={"architect.md": make_agent(lines)},
            expected="order",
        )

    def test_architect_allow_rule_fails(self) -> None:
        config, fixture, _ = self.setup_verified()
        lines = list(make_verified_architect_lines())
        lines[2] = f"  {SYNTHETIC_WIRE_IDS[0]}: allow"
        self.check_bad(
            config=config,
            fixture=fixture,
            agent_overrides={"architect.md": make_agent(tuple(lines))},
            expected="ask",
        )

    def test_non_architect_ask_fails(self) -> None:
        config, fixture, agents = self.setup_verified()
        agents["developer.md"] = make_agent(
            DEFAULT_PERMISSION_LINES + (f"  {SYNTHETIC_WIRE_IDS[0]}: ask",)
        )
        self.check_bad(
            config=config,
            fixture=fixture,
            agent_overrides=agents,
            expected="developer.md",
        )

    def test_ask_for_non_metadata_default_tool_fails(self) -> None:
        config, fixture, _ = self.setup_verified()
        lines = list(make_verified_architect_lines())
        lines[3] = f"  {SYNTHETIC_WIRE_IDS[3]}: ask"
        self.check_bad(
            config=config,
            fixture=fixture,
            agent_overrides={"architect.md": make_agent(tuple(lines))},
            expected="Search",
        )

    def test_search_or_read_group_disposition_ask_once_fails(self) -> None:
        for index in (3, 4):
            with self.subTest(index=index):
                fixture = valid_fixture(wire_ids_verified=True)
                tools = fixture["default_tools"]
                tools[index]["disposition"] = "architect-ask-once"
                self.check_bad(fixture=fixture, expected="disposition")

    def test_duplicate_or_blank_wire_id_fails(self) -> None:
        fixture = valid_fixture(wire_ids_verified=True)
        tools = fixture["default_tools"]
        tools[1]["wire_id"] = tools[0]["wire_id"]
        self.check_bad(fixture=fixture, expected="wire_id")

    def test_wildcard_wire_id_fails(self) -> None:
        fixture = valid_fixture(wire_ids_verified=True)
        tools = fixture["default_tools"]
        tools[0]["wire_id"] = "ODOO_*"
        self.check_bad(fixture=fixture, expected="wire_id")

    def test_unverified_fixture_with_non_null_wire_id_fails(self) -> None:
        fixture = valid_fixture(wire_ids_verified=False)
        fixture["default_tools"][0]["wire_id"] = SYNTHETIC_WIRE_IDS[0]
        self.check_bad(fixture=fixture, expected="wire_id")

    def test_missing_verified_fixture_tool_fails(self) -> None:
        fixture = valid_fixture(wire_ids_verified=True)
        tools = fixture["default_tools"]
        tools.pop()
        self.check_bad(fixture=fixture, expected="default_tools")


class DocsInvariantTest(OdooCheckerTestCase):
    def mutate_docs(self, rel_path: str, text: str) -> None:
        docs = dict(VALID_DOCS)
        docs[rel_path] = text
        self.check_bad(docs=docs)

    def test_missing_madr_fails(self) -> None:
        docs = {k: v for k, v in VALID_DOCS.items() if "0040" not in k}
        self.check_bad(docs=docs, expected="MADR-0040")

    def test_madr_not_proposed_or_accepted_fails(self) -> None:
        self.mutate_docs(
            "docs/adr/0040-configure-odoo-20-mcp.md",
            VALID_DOCS["docs/adr/0040-configure-odoo-20-mcp.md"].replace(
                "**Status:** proposed", "**Status:** deprecated"
            ),
        )

    def test_accepted_madr_must_be_indexed(self) -> None:
        docs = dict(VALID_DOCS)
        docs["docs/adr/0040-configure-odoo-20-mcp.md"] = docs[
            "docs/adr/0040-configure-odoo-20-mcp.md"
        ].replace("**Status:** proposed", "**Status:** accepted")
        docs["docs/adr/README.md"] = "# MADR index\n"
        self.check_bad(docs=docs, expected="indexed")

    def test_proposed_madr_must_not_be_indexed(self) -> None:
        docs = dict(VALID_DOCS)
        docs["docs/adr/README.md"] = (
            "# MADR index\n| [0040 — Odoo](0040-configure-odoo-20-mcp.md) |\n"
        )
        self.check_bad(docs=docs, expected="proposed")

    def test_madr_missing_residual_fails(self) -> None:
        text = VALID_DOCS["docs/adr/0040-configure-odoo-20-mcp.md"].replace(
            "server-instruction", "instructions"
        )
        self.mutate_docs("docs/adr/0040-configure-odoo-20-mcp.md", text)

    def test_arc42_03_missing_residual_terms_fails(self) -> None:
        self.mutate_docs(
            "docs/architecture/arc42/03-cross-cutting-and-security.md",
            "ODOO MADR-0040 Medium metadata-only\n",
        )

    def test_admin_guide_missing_logout_fails(self) -> None:
        text = VALID_DOCS["docs/Admin-and-User-Guide.md"].replace(
            "opencode mcp logout ODOO", "logout"
        )
        self.mutate_docs("docs/Admin-and-User-Guide.md", text)


if __name__ == "__main__":
    unittest.main()
