#!/usr/bin/env python3
"""Regression tests for harness/probes/verify-reviewer-tool-surface.py (#528 AC5).

The read-only operator probe proves the two-layer convergence of the reviewer
MCP write-surface reduction:

  | Configuration                         | MCP advertised | OpenCode effective |
  | Final command with 16 excludes        | 29             | 29                 |
  | Same toolsets without excludes        | 45             | 29                 |

Tests are hermetic (stdlib unittest, no network, no pinned binary, no real
OpenCode install): a fake MCP stdio server answers only initialize/tools/list
and a fake ``opencode`` binary returns the resolved ``debug agents`` payload.
They also assert that no ``tools/call`` is ever sent and that token-like
environment values never appear in probe output.

Run:
    python3 harness/config-validation/test_reviewer_tool_surface_probe.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
PROBE = REPO_ROOT / "harness" / "probes" / "verify-reviewer-tool-surface.py"
INVENTORY_REL = Path("harness") / "config-validation" / "reviewer-tool-inventory.json"

REVIEWER_TOOLSETS = ("context", "repos", "pull_requests", "issues")
REVIEWER_REVIEW_WRITE_TOOLS = (
    "pull_request_review_write",
    "add_comment_to_pending_review",
)
REVIEWER_DENY_TOOLS = (
    "issue_write",
    "add_issue_comment",
    "sub_issue_write",
    "update_issue_comment",
    "merge_pull_request",
    "create_pull_request",
    "update_pull_request",
    "update_pull_request_branch",
    "add_reply_to_pull_request_comment",
    "push_files",
    "create_or_update_file",
    "delete_file",
    "create_branch",
    "create_repository",
    "fork_repository",
    "update_issue_status",
)
REVIEWER_EXCLUDE_ARG = "--exclude-tools=" + ",".join(REVIEWER_DENY_TOOLS)
REVIEWER_TOOLS = (
    "add_comment_to_pending_review",
    "add_issue_comment",
    "add_reply_to_pull_request_comment",
    "create_branch",
    "create_or_update_file",
    "create_pull_request",
    "create_repository",
    "delete_file",
    "fork_repository",
    "get_commit",
    "get_file_blame",
    "get_file_contents",
    "get_label",
    "get_latest_release",
    "get_me",
    "get_release_by_tag",
    "get_tag",
    "get_team_members",
    "get_teams",
    "issue_read",
    "issue_write",
    "list_branches",
    "list_commits",
    "list_issue_fields",
    "list_issue_types",
    "list_issues",
    "list_pull_requests",
    "list_releases",
    "list_repository_collaborators",
    "list_tags",
    "merge_pull_request",
    "pull_request_read",
    "pull_request_review_write",
    "push_files",
    "search_code",
    "search_commits",
    "search_issues",
    "search_pull_requests",
    "search_repositories",
    "sub_issue_write",
    "ui_get",
    "update_issue_comment",
    "update_issue_status",
    "update_pull_request",
    "update_pull_request_branch",
)

FAKE_MCP_TEMPLATE = '''#!/usr/bin/env python3
import json
import sys

TOOLS = __TOOLS__
EXCLUDED = set()
METHODS_FILE = __METHODS_FILE__


def log(method):
    with open(METHODS_FILE, "a", encoding="utf-8") as handle:
        handle.write(method + "\\n")


for arg in sys.argv[1:]:
    if arg.startswith("--exclude-tools="):
        EXCLUDED.update(arg.split("=", 1)[1].split(","))

advertised = [tool for tool in TOOLS if tool not in EXCLUDED]

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    message = json.loads(line)
    method = message.get("method")
    if method:
        log(method)
    if message.get("id") == 1:
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "serverInfo": {"name": "fake", "version": "0"},
                    },
                }
            ),
            flush=True,
        )
    elif message.get("id") == 2:
        print(
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "result": {"tools": [{"name": tool} for tool in advertised]},
                }
            ),
            flush=True,
        )
        break
'''

FAKE_OPENCODE_SCRIPT = '''#!/usr/bin/env python3
import pathlib
import sys

data = pathlib.Path(__file__).with_name("opencode-agents.json")
sys.stdout.write(data.read_text(encoding="utf-8"))
'''


def valid_fixture() -> dict[str, object]:
    return {
        "mcp_version": "2.4.2",
        "toolsets": list(REVIEWER_TOOLSETS),
        "tools": list(REVIEWER_TOOLS),
        "review_write_tools": list(REVIEWER_REVIEW_WRITE_TOOLS),
        "non_review_write_set": list(REVIEWER_DENY_TOOLS),
        "exclude_tools": list(REVIEWER_DENY_TOOLS),
    }


def reviewer_permissions(
    denies: tuple[str, ...] = REVIEWER_DENY_TOOLS,
) -> list[dict[str, str]]:
    rules = [
        {"action": "*", "resource": "*", "effect": "allow"},
        {"action": "GITHUB_*", "resource": "*", "effect": "deny"},
        {"action": "GITHUB_CODE_REVIEWER_*", "resource": "*", "effect": "allow"},
    ]
    rules.extend(
        {
            "action": f"GITHUB_CODE_REVIEWER_{tool}",
            "resource": "*",
            "effect": "deny",
        }
        for tool in denies
    )
    return rules


def write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)


class ProbeTestCase(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.methods_file = self.root / "mcp-methods.log"
        self.mcp_binary = self.root / "fake-github-mcp-server"
        write_executable(
            self.mcp_binary,
            FAKE_MCP_TEMPLATE.replace(
                "__TOOLS__", json.dumps(list(REVIEWER_TOOLS))
            ).replace("__METHODS_FILE__", json.dumps(str(self.methods_file))),
        )
        write_executable(self.bin_dir / "opencode", FAKE_OPENCODE_SCRIPT)

    def write_opencode_agents(
        self, permissions: list[dict[str, str]]
    ) -> None:
        payload = [{"id": "code-reviewer", "permissions": permissions}]
        (self.bin_dir / "opencode-agents.json").write_text(
            json.dumps(payload), encoding="utf-8"
        )

    def write_repo(
        self,
        command: list[str] | None = None,
        permissions: list[dict[str, str]] | None = None,
        fixture: dict[str, object] | None = None,
    ) -> None:
        if command is None:
            command = [
                str(self.mcp_binary),
                "stdio",
                "--toolsets=context,repos,pull_requests,issues",
                REVIEWER_EXCLUDE_ARG,
            ]
        config = {
            "mcp": {
                "GITHUB_CODE_REVIEWER": {
                    "type": "local",
                    "command": command,
                    "enabled": True,
                }
            }
        }
        (self.root / "opencode.jsonc").write_text(
            "// fixture comment exercising the JSONC stripper\n"
            + json.dumps(config, indent=2)
            + "\n",
            encoding="utf-8",
        )
        inventory = self.root / INVENTORY_REL
        inventory.parent.mkdir(parents=True, exist_ok=True)
        inventory.write_text(
            json.dumps(valid_fixture() if fixture is None else fixture, indent=2)
            + "\n",
            encoding="utf-8",
        )
        self.write_opencode_agents(
            reviewer_permissions() if permissions is None else permissions
        )

    def run_probe(
        self, env_extra: dict[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": f"{self.bin_dir}:{os.environ.get('PATH', '')}",
            "HOME": str(self.home),
        }
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [sys.executable, str(PROBE), str(self.root)],
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
            check=False,
        )


class ConvergenceEvidenceTests(ProbeTestCase):
    def test_proves_29_29_and_45_advertised_to_29_effective(self) -> None:
        self.write_repo()
        token = "dummy-secret-token-never-printed"
        result = self.run_probe({"GITHUB_TOKEN_CODE_REVIEWER": token})
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn("advertised (with excludes): 29", output)
        self.assertIn("effective (with excludes): 29", output)
        self.assertIn("advertised (without excludes): 45", output)
        self.assertIn("effective (without excludes): 29", output)
        self.assertIn("PASS verify-reviewer-tool-surface", output)
        self.assertNotIn(token, output)
        methods = (
            self.methods_file.read_text(encoding="utf-8").splitlines()
            if self.methods_file.exists()
            else []
        )
        self.assertTrue(methods, "probe must enumerate via MCP stdio")
        self.assertNotIn("tools/call", methods)
        self.assertEqual(
            set(methods),
            {"initialize", "notifications/initialized", "tools/list"},
        )

    def test_fails_when_permission_layer_leaves_no_excludes_at_45(self) -> None:
        self.write_repo(permissions=reviewer_permissions(denies=()))
        result = self.run_probe()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("effective (without excludes): 45", output)
        self.assertIn("expected 29", output)

    def test_fails_when_exclude_typo_leaves_a_write_advertised(self) -> None:
        typo_entries = tuple(
            "merge_pull_requests" if tool == "merge_pull_request" else tool
            for tool in REVIEWER_DENY_TOOLS
        )
        command = [
            str(self.mcp_binary),
            "stdio",
            "--toolsets=context,repos,pull_requests,issues",
            "--exclude-tools=" + ",".join(typo_entries),
        ]
        self.write_repo(command=command)
        result = self.run_probe()
        output = result.stdout + result.stderr
        self.assertNotEqual(result.returncode, 0, output)
        self.assertIn("advertised (with excludes): 30", output)
        self.assertIn("merge_pull_request", output)

    def test_fails_closed_when_fixture_is_missing(self) -> None:
        self.write_repo()
        (self.root / INVENTORY_REL).unlink()
        result = self.run_probe()
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("reviewer-tool-inventory.json", result.stdout + result.stderr)


class PermissionResolverTests(unittest.TestCase):
    def load_probe(self) -> ModuleType:
        spec = importlib.util.spec_from_file_location(
            "verify_reviewer_tool_surface", PROBE
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_resolver_is_last_match_wins(self) -> None:
        module = self.load_probe()
        rules = [
            {"action": "*", "resource": "*", "effect": "allow"},
            {"action": "GITHUB_CODE_REVIEWER_*", "resource": "*", "effect": "allow"},
            {
                "action": "GITHUB_CODE_REVIEWER_merge_pull_request",
                "resource": "*",
                "effect": "deny",
            },
        ]
        self.assertEqual(
            module.resolve_effective_tools(
                ["merge_pull_request", "pull_request_review_write"], rules
            ),
            ["pull_request_review_write"],
        )

    def test_resolver_default_deny_and_later_allow_override(self) -> None:
        module = self.load_probe()
        self.assertEqual(module.resolve_effective_tools(["get_me"], []), [])
        rules = [
            {"action": "GITHUB_CODE_REVIEWER_*", "resource": "*", "effect": "deny"},
            {"action": "GITHUB_CODE_REVIEWER_get_me", "resource": "*", "effect": "allow"},
        ]
        self.assertEqual(
            module.resolve_effective_tools(["get_me"], rules), ["get_me"]
        )


if __name__ == "__main__":
    unittest.main()
