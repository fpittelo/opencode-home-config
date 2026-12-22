#!/usr/bin/env python3
"""Regression tests for check_hostinger_mcp.py (#623 AC5, MADR-0041).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker enforces the Hostinger API MCP static invariants: the single
enabled hosted remote ``mcp.servers.HOSTINGER`` entry with OAuth defaults and
hardening pins, no ``HOSTINGER_API_TOKEN`` anywhere, root default-deny baseline
plus MCP resource denies and the ``skill`` namespace deny for ``HOSTINGER:*``,
exact per-agent tier allow/deny sets bound bidirectionally to the committed
7-tool classification fixture, and non-executing last-match-wins permission
engine probes for every agent. Negative cases cover wildcard allow, allowed
destructive tool, token present, uncovered/gap tool, mis-ordered rule,
HOSTINGER skill allowed, unknown rule name and a duplicate fixture key.

Run:
    python3 harness/config-validation/test_check_hostinger_mcp.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_hostinger_mcp.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_REL = Path("harness") / "config-validation" / "hostinger-mcp-tool-classification.json"

SERVER_ENTRY = {
    "type": "remote",
    "url": "https://mcp.hostinger.com",
    "codemode": False,
    "pool": False,
    "timeout": {"startup": 30000, "catalog": 30000, "execution": 60000},
}

FIXTURE = {
    "server": "HOSTINGER",
    "unknown_disposition": "deny",
    "tools": {
        "search": "read",
        "execute-read": "read",
        "multi-execute-read": "read",
        "execute-write": "write",
        "multi-execute-write": "write",
        "execute-destructive": "delete",
        "multi-execute-destructive": "delete",
    },
}

READ_TOOL_KEYS = (
    "HOSTINGER_search",
    "HOSTINGER_execute-read",
    "HOSTINGER_multi-execute-read",
)
WRITE_TOOL_KEYS = (
    "HOSTINGER_execute-write",
    "HOSTINGER_multi-execute-write",
)
DELETE_TOOL_KEYS = (
    "HOSTINGER_execute-destructive",
    "HOSTINGER_multi-execute-destructive",
)
ALL_AGENTS = (
    "architect",
    "coach",
    "code-reviewer",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)


def root_permission() -> dict[str, object]:
    return {
        "HOSTINGER_*": "deny",
        "opencode_list_mcp_resources": {"HOSTINGER": "deny"},
        "opencode_read_mcp_resource": {"HOSTINGER:*": "deny"},
        "skill": {"HOSTINGER:*": "deny"},
    }


def agent_permission(name: str) -> dict[str, object]:
    permission: dict[str, object] = {"HOSTINGER_*": "deny"}
    if name in ("architect", "cyber-security"):
        permission.update({key: "allow" for key in READ_TOOL_KEYS})
    elif name == "devops":
        permission.update({key: "allow" for key in READ_TOOL_KEYS + WRITE_TOOL_KEYS})
        permission.update({key: "deny" for key in DELETE_TOOL_KEYS})
    permission["opencode_list_mcp_resources"] = {"HOSTINGER": "deny"}
    permission["opencode_read_mcp_resource"] = {"HOSTINGER:*": "deny"}
    permission["skill"] = {"HOSTINGER:*": "deny"}
    return permission


def config_text(
    entry: dict[str, object] | None = None,
    permission: dict[str, object] | None = None,
    extra: str = "",
) -> str:
    server = SERVER_ENTRY if entry is None else entry
    root_perm = root_permission() if permission is None else permission
    payload = {
        "mcp": {"servers": {"HOSTINGER": server}},
        "permission": root_perm,
    }
    return json.dumps(payload, indent=2) + extra


def agent_text(name: str, permission: dict[str, object] | None = None) -> str:
    rules = agent_permission(name) if permission is None else permission
    lines = ["---", 'description: "fixture"', "mode: primary", "permission:"]

    def render(mapping: dict[str, object], indent: str) -> None:
        for key, value in mapping.items():
            if isinstance(value, dict):
                lines.append(f"{indent}{json.dumps(key)}:")
                render(value, indent + "  ")
            else:
                lines.append(f"{indent}{json.dumps(key)}: {value}")

    render(rules, "  ")
    lines.extend(["---", "", "Fixture agent body.", ""])
    return "\n".join(lines)


def build_repo(
    *,
    config: str | None = None,
    agents: dict[str, str] | None = None,
    fixture: dict[str, object] | None = None,
    fixture_raw: str | None = None,
) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "opencode.jsonc").write_text(
        config if config is not None else config_text(), encoding="utf-8"
    )
    agents_dir = root / "agents"
    agents_dir.mkdir()
    if agents is None:
        for name in ALL_AGENTS:
            (agents_dir / f"{name}.md").write_text(agent_text(name), encoding="utf-8")
    else:
        for name, text in agents.items():
            (agents_dir / f"{name}.md").write_text(text, encoding="utf-8")
    fixture_path = root / FIXTURE_REL
    fixture_path.parent.mkdir(parents=True)
    if fixture_raw is not None:
        fixture_path.write_text(fixture_raw, encoding="utf-8")
    else:
        fixture_path.write_text(
            json.dumps(FIXTURE if fixture is None else fixture, indent=2),
            encoding="utf-8",
        )
    return root


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


def agents_with(name: str, permission: dict[str, object]) -> dict[str, str]:
    return {
        agent: agent_text(agent, permission if agent == name else None)
        for agent in ALL_AGENTS
    }


class HostingerMcpGateTests(unittest.TestCase):
    def assert_gate_fails(
        self, proc: subprocess.CompletedProcess[str], *fragments: str
    ) -> None:
        output = proc.stdout + proc.stderr
        self.assertEqual(
            proc.returncode,
            1,
            f"expected exit 1, got {proc.returncode}:\n{output}",
        )
        for fragment in fragments:
            self.assertIn(fragment, output)

    def test_real_repository_passes(self) -> None:
        proc = run_checker(REPO_ROOT)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_valid_fixture_passes(self) -> None:
        proc = run_checker(build_repo())
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_wildcard_allow_fails(self) -> None:
        permission = agent_permission("devops")
        permission["HOSTINGER_*"] = "allow"
        proc = run_checker(build_repo(agents=agents_with("devops", permission)))
        self.assert_gate_fails(proc, "wildcard", "HOSTINGER_*")

    def test_destructive_tool_allowed_fails(self) -> None:
        permission = agent_permission("devops")
        permission["HOSTINGER_execute-destructive"] = "allow"
        proc = run_checker(build_repo(agents=agents_with("devops", permission)))
        self.assert_gate_fails(proc, "HOSTINGER_execute-destructive", "deny")

    def test_token_present_fails(self) -> None:
        proc = run_checker(
            build_repo(config=config_text(extra="\n// HOSTINGER_API_TOKEN\n"))
        )
        self.assert_gate_fails(proc, "HOSTINGER_API_TOKEN")

    def test_uncovered_gap_tool_fails(self) -> None:
        permission = agent_permission("architect")
        del permission["HOSTINGER_search"]
        proc = run_checker(build_repo(agents=agents_with("architect", permission)))
        self.assert_gate_fails(proc, "gap", "HOSTINGER_search")

    def test_misordered_destructive_deny_before_allow_fails(self) -> None:
        ordered: dict[str, object] = {"HOSTINGER_*": "deny"}
        ordered.update({key: "deny" for key in DELETE_TOOL_KEYS})
        ordered.update({key: "allow" for key in READ_TOOL_KEYS + WRITE_TOOL_KEYS})
        ordered["opencode_list_mcp_resources"] = {"HOSTINGER": "deny"}
        ordered["opencode_read_mcp_resource"] = {"HOSTINGER:*": "deny"}
        ordered["skill"] = {"HOSTINGER:*": "deny"}
        proc = run_checker(build_repo(agents=agents_with("devops", ordered)))
        self.assert_gate_fails(proc, "order", "destructive")

    def test_hostinger_skill_allowed_fails(self) -> None:
        permission = agent_permission("architect")
        permission["skill"] = {"HOSTINGER:*": "allow"}
        proc = run_checker(build_repo(agents=agents_with("architect", permission)))
        self.assert_gate_fails(proc, "skill", "HOSTINGER:*")

    def test_unknown_rule_name_fails(self) -> None:
        permission = agent_permission("architect")
        permission["HOSTINGER_unknown_tool"] = "allow"
        proc = run_checker(build_repo(agents=agents_with("architect", permission)))
        self.assert_gate_fails(proc, "unknown", "HOSTINGER_unknown_tool")

    def test_duplicate_fixture_key_fails(self) -> None:
        raw = json.dumps(FIXTURE, indent=2).replace(
            '"search": "read",',
            '"search": "read",\n    "search": "read",',
        )
        proc = run_checker(build_repo(fixture_raw=raw))
        self.assert_gate_fails(proc, "duplicate", "search")


if __name__ == "__main__":
    unittest.main()
