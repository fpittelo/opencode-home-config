#!/usr/bin/env python3
"""Regression tests for check_coach_exclusivity.py (namespace-exclusivity gate).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker enforces the namespace-exclusivity permission invariant for every
governed MCP namespace — global default-deny baseline in opencode.jsonc,
explicit per-agent restatement in agents/*.md, and "allow" reserved to the
designated whitelist agents:

  COACH_*           key COACH_MAIN_*, allow only coach.md (#150 AC1-AC3;
                    the COACH_DEV_*/COACH_QA_* toggle keys retired, #500)
  BROWSER_*         key BROWSER_*, allow only developer.md + devops.md
                    (#207 AC3, MADR-0009)
  GITHUB_SECURITY_* key GITHUB_SECURITY_*, allow only cyber-security.md
                    (#252, MADR-0011 C2)
  openrouter_*      key OPENROUTER_*, allow only architect.md + coach.md
                    (#365, MADR-0008 — audit finding D2; key case renamed
                    from openrouter_* by #510 — the key IS the /mcps display
                    name and the tool namespace, case-sensitive on Linux)
  GITHUB_CODE_REVIEWER_* key GITHUB_CODE_REVIEWER_*, allow only
                    code-reviewer.md (#365, MADR-0008 — audit finding D2)

Cases are parametrized over all six namespaces (subTest) against a combined
multi-namespace fixture, so a namespace must be enforced on its own merits —
a checker that silently ignores a namespace fails the negative cases. The
GITHUB_ACTIONS namespace retired with MADR-0022 (#401): its CI-triage posture
is re-homed on the pinned gh CLI and enforced by the bash tiers gate
(harness/config-validation/check_bash_permission_tiers.py, Gate 16), so its
cases were removed with the namespace. The partial-allow posture gets
dedicated negative cases: a missing tool-level key, a wrong tool-level value,
an extra tool-level key outside the governed whitelist (drift, also for the
partial-allow agent itself), a tool-level key declared by a non-partial agent,
and a wildcard flip to allow for the partial-allow agent. A positive control
pins the real repository state (the subject of the run-config-gate.sh
exclusivity gate and its ci.yml twin).

The GITHUB_PROJECTS namespace retired with MADR-0022 (#400): the Projects v2
MCP server, its root baseline and the governed partial allow are removed —
no replacement surface exists (doc-only retirement).

The gate also pins the GITHUB_SECURITY server flags (#252/MADR-0011 C8,
2026-12-08 audit): the server exists enabled, its binary basename is exactly
``github-mcp-server``, it carries exactly one ``--toolsets=`` argument whose
comma-split value as a SET equals code_security/secret_protection/dependabot
(reorder passes, extra/dropped/duplicate entries fail), and it carries
``--read-only``. Dedicated negative cases cover each mutation plus the
removed-server case; two positive controls prove the valid config and a
reordered toolset value pass.

The GITHUB_CODE_REVIEWER `issues` read posture is pinned the same way (#526,
MADR-0022 addendum 2026-12-13): the server exists enabled, launches
``github-mcp-server``, carries exactly one ``--toolsets=`` whose SET equals
{context, repos, pull_requests, issues} (a reordered CSV passes; a dropped
``issues`` fails), carries neither ``--features`` nor ``--read-only``, and
exactly four issue-write tool denies (``issue_write``, ``add_issue_comment``,
``sub_issue_write``, ``update_issue_comment``) exist ONLY in code-reviewer.md,
after the ``GITHUB_CODE_REVIEWER_*: allow`` line and in that exact order
(last-match-wins). Negative cases cover each missing deny, a wrong value, a
reordered pair, a deny before the allow, a deny in another agent, a
root-level tool-specific key, and an unknown reviewer tool key.

The #494 contract pins the coach doctrine split: ``skills/coach/SKILL.md`` is
the single coaching SSOT (Part A immutable methodology vs Part B Frederic's
standing personal defaults), and ``agents/coach.md`` only delegates to it
(mandatory ``coach`` skill activation, zero duplicated doctrine).

Run:
    python3 harness/config-validation/test_check_coach_exclusivity.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_coach_exclusivity.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
COACH_SKILL = REPO_ROOT / "skills" / "coach" / "SKILL.md"
COACH_AGENT = REPO_ROOT / "agents" / "coach.md"

# Namespace under test -> (canonical permission keys, whitelist agent files).
NAMESPACE_CASES = {
    "COACH": (
        ("COACH_MAIN_*",),
        ("coach.md",),
    ),
    "BROWSER": (
        ("BROWSER_*",),
        ("developer.md", "devops.md"),
    ),
    "GITHUB_SECURITY": (
        ("GITHUB_SECURITY_*",),
        ("cyber-security.md",),
    ),
    "OPENROUTER": (
        ("OPENROUTER_*",),
        ("architect.md", "coach.md"),
    ),
    "GITHUB_CODE_REVIEWER": (
        ("GITHUB_CODE_REVIEWER_*",),
        ("code-reviewer.md",),
    ),
    # #539: the read-only Google Workspace vertical slice is @architect-only.
    "GOOGLE_WORKSPACE": (
        ("GOOGLE_WORKSPACE_*",),
        ("architect.md",),
    ),
}

# Namespace -> agent file -> required tool-level permission keys beyond the
# namespace wildcard (governed partial-allow posture, #252/MADR-0011 C3,
# #311/MADR-0014). Both postures retired with their servers (MADR-0022):
# GITHUB_ACTIONS (#401) moved to the gh CLI under the bash tiers gate,
# GITHUB_PROJECTS (#400) retired with the Projects v2 namespace.
PARTIAL_ALLOW_CASES = {}

# #526 (MADR-0022 addendum 2026-12-13): the reviewer server exposes exactly
# these four toolsets — `issues` is added for independent AC reads.
REVIEWER_TOOLSETS = ("context", "repos", "pull_requests", "issues")
REVIEWER_COMMAND = (
    "{env:HOME}/.local/bin/github-mcp-server",
    "stdio",
    "--toolsets=context,repos,pull_requests,issues",
)
# Required issue-write denies, in mandated order (last-match-wins).
REVIEWER_DENY_KEYS = (
    "GITHUB_CODE_REVIEWER_issue_write",
    "GITHUB_CODE_REVIEWER_add_issue_comment",
    "GITHUB_CODE_REVIEWER_sub_issue_write",
    "GITHUB_CODE_REVIEWER_update_issue_comment",
)

AGENT_NAMES = (
    "architect",
    "coach",
    "code-reviewer",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)


def valid_permission() -> dict[str, str]:
    """Global baseline: every canonical key of every namespace denied."""
    permission: dict[str, str] = {}
    for keys, _ in NAMESPACE_CASES.values():
        for key in keys:
            permission[key] = "deny"
    return permission


def valid_agent_rules(name: str) -> dict[str, str]:
    """Per-agent posture: allow iff whitelist agent, plus partial-allow keys."""
    rules: dict[str, str] = {}
    for keys, allow_agents in NAMESPACE_CASES.values():
        value = "allow" if f"{name}.md" in allow_agents else "deny"
        for key in keys:
            rules[key] = value
    for partials in PARTIAL_ALLOW_CASES.values():
        partial = partials.get(f"{name}.md")
        if partial:
            rules.update(partial)
    # #526: the reviewer tool-level denies follow the namespace wildcard.
    if f"{name}.md" == "code-reviewer.md":
        for key in REVIEWER_DENY_KEYS:
            rules[key] = "deny"
    return rules


# Exact GITHUB_SECURITY command from opencode.jsonc (#252/MADR-0011 C8): the
# pinned binary, stdio transport, the three alert toolsets, and --read-only.
GITHUB_SECURITY_COMMAND = (
    "{env:HOME}/.local/bin/github-mcp-server",
    "stdio",
    "--toolsets=code_security,secret_protection,dependabot",
    "--read-only",
)


def valid_mcp() -> dict[str, object]:
    """Canonical MCP topology: COACH_MAIN, GITHUB_SECURITY, reviewer, OpenRouter."""
    return {
        "COACH_MAIN": {
            "type": "local",
            "command": [
                "podman",
                "run",
                "-i",
                "--rm",
                "--pull=missing",
                "ghcr.io/fpittelo/coach:latest",
            ],
            "enabled": True,
        },
        "GITHUB_SECURITY": {
            "type": "local",
            "command": list(GITHUB_SECURITY_COMMAND),
            "environment": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "{env:GITHUB_PERSONAL_ACCESS_TOKEN}"
            },
            "enabled": True,
        },
        # #526: the reviewer server reads issues, denies every issue write.
        "GITHUB_CODE_REVIEWER": {
            "type": "local",
            "command": list(REVIEWER_COMMAND),
            "environment": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "{env:GITHUB_TOKEN_CODE_REVIEWER}"
            },
            "enabled": True,
        },
        # #510: the key IS the /mcps display name and the tool namespace.
        "OPENROUTER": {
            "type": "remote",
            "url": "https://mcp.openrouter.ai/mcp",
            "enabled": True,
        },
    }


def agent_spec_text(name: str, rules: dict[str, str]) -> str:
    """Minimal agent spec: YAML front-matter permission block + body."""
    lines = [
        "---",
        f'description: "{name} test spec"',
        "mode: subagent",
        "permission:",
    ]
    lines += [f"  {key}: {value}" for key, value in rules.items()]
    lines += ["---", "", f"{name} test body.", ""]
    return "\n".join(lines)


def build_repo(
    permission: dict[str, str],
    agent_rules: dict[str, dict[str, str]],
    config_text: str | None = None,
    mcp: dict[str, object] | None = None,
) -> Path:
    """Materialize a throwaway repo (opencode.jsonc + agents/) and return it."""
    root = Path(tempfile.mkdtemp())
    agents_dir = root / "agents"
    agents_dir.mkdir()
    if config_text is None:
        config_text = (
            json.dumps(
                {"permission": permission, "mcp": valid_mcp() if mcp is None else mcp},
                indent=2,
            )
            + "\n"
        )
    (root / "opencode.jsonc").write_text(config_text, encoding="utf-8")
    for name in AGENT_NAMES:
        rules = agent_rules[name] if name in agent_rules else valid_agent_rules(name)
        (agents_dir / f"{name}.md").write_text(
            agent_spec_text(name, rules), encoding="utf-8"
        )
    return root


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    """Run the checker CLI against a repo root."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


class GateTestCase(unittest.TestCase):
    """Shared assertion: the checker exits 1 and names the offending context."""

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


class NamespaceExclusivityTests(GateTestCase):
    """Parametrized negative/positive cases for all governed namespaces."""

    def test_valid_combined_config_passes(self) -> None:
        proc = run_checker(build_repo(valid_permission(), {}))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_missing_global_baseline_key_fails(self) -> None:
        for namespace, (keys, _) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                permission = valid_permission()
                del permission[keys[0]]
                proc = run_checker(build_repo(permission, {}))
                self.assert_gate_fails(proc, keys[0], "must be")

    def test_wrong_global_baseline_value_fails(self) -> None:
        for namespace, (keys, _) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                permission = valid_permission()
                permission[keys[0]] = "allow"
                proc = run_checker(build_repo(permission, {}))
                self.assert_gate_fails(proc, keys[0], "must be")

    def test_pattern_drift_key_in_config_fails(self) -> None:
        for namespace, (keys, _) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                permission = valid_permission()
                permission[f"{namespace}_LEGACY_*"] = "deny"
                proc = run_checker(build_repo(permission, {}))
                self.assert_gate_fails(proc, f"{namespace}_LEGACY_*", "unexpected")

    def test_missing_agent_key_fails(self) -> None:
        for namespace, (keys, _) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                rules = valid_agent_rules("scrum-master")
                del rules[keys[0]]
                proc = run_checker(
                    build_repo(valid_permission(), {"scrum-master": rules})
                )
                self.assert_gate_fails(proc, "scrum-master.md", keys[0])

    def test_allow_outside_whitelist_fails(self) -> None:
        for namespace, (keys, allow_agents) in NAMESPACE_CASES.items():
            outsider = next(
                name for name in AGENT_NAMES if f"{name}.md" not in allow_agents
            )
            with self.subTest(namespace=namespace, agent=outsider):
                rules = valid_agent_rules(outsider)
                rules[keys[0]] = "allow"
                proc = run_checker(build_repo(valid_permission(), {outsider: rules}))
                self.assert_gate_fails(proc, f"{outsider}.md", keys[0])

    def test_deny_in_whitelist_agent_fails(self) -> None:
        for namespace, (keys, allow_agents) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                insider = sorted(allow_agents)[0].removesuffix(".md")
                rules = valid_agent_rules(insider)
                rules[keys[0]] = "deny"
                proc = run_checker(build_repo(valid_permission(), {insider: rules}))
                self.assert_gate_fails(proc, f"{insider}.md", keys[0])

    def test_pattern_drift_key_in_agent_fails(self) -> None:
        for namespace, (keys, _) in NAMESPACE_CASES.items():
            with self.subTest(namespace=namespace):
                rules = valid_agent_rules("architect")
                rules[f"{namespace}_EXTRA_*"] = "deny"
                proc = run_checker(build_repo(valid_permission(), {"architect": rules}))
                self.assert_gate_fails(proc, "architect.md", f"{namespace}_EXTRA_*")

    def test_partial_allow_missing_tool_key_fails(self) -> None:
        for namespace, partials in PARTIAL_ALLOW_CASES.items():
            for agent_file, partial in partials.items():
                key = sorted(partial)[0]
                with self.subTest(namespace=namespace, agent=agent_file, key=key):
                    rules = valid_agent_rules(agent_file.removesuffix(".md"))
                    del rules[key]
                    proc = run_checker(
                        build_repo(
                            valid_permission(), {agent_file.removesuffix(".md"): rules}
                        )
                    )
                    self.assert_gate_fails(proc, agent_file, key)

    def test_partial_allow_wrong_tool_value_fails(self) -> None:
        for namespace, partials in PARTIAL_ALLOW_CASES.items():
            for agent_file, partial in partials.items():
                key = sorted(partial)[0]
                wrong = "deny" if partial[key] == "allow" else "allow"
                with self.subTest(namespace=namespace, agent=agent_file, key=key):
                    rules = valid_agent_rules(agent_file.removesuffix(".md"))
                    rules[key] = wrong
                    proc = run_checker(
                        build_repo(
                            valid_permission(), {agent_file.removesuffix(".md"): rules}
                        )
                    )
                    self.assert_gate_fails(proc, agent_file, key)


    def test_partial_allow_wildcard_flip_fails(self) -> None:
        """The partial-allow agent must keep the namespace wildcard denied."""
        for namespace, partials in PARTIAL_ALLOW_CASES.items():
            for agent_file in partials:
                with self.subTest(namespace=namespace, agent=agent_file):
                    rules = valid_agent_rules(agent_file.removesuffix(".md"))
                    rules[f"{namespace}_*"] = "allow"
                    proc = run_checker(
                        build_repo(
                            valid_permission(),
                            {agent_file.removesuffix(".md"): rules},
                        )
                    )
                    self.assert_gate_fails(proc, agent_file, f"{namespace}_*")

    def test_agent_without_front_matter_fails(self) -> None:
        root = build_repo(valid_permission(), {})
        (root / "agents" / "devops.md").write_text(
            "# no front matter\n", encoding="utf-8"
        )
        proc = run_checker(root)
        self.assert_gate_fails(proc, "devops.md", "no YAML front-matter")

    def test_invalid_jsonc_config_fails(self) -> None:
        proc = run_checker(
            build_repo(valid_permission(), {}, config_text="{ not jsonc }")
        )
        self.assert_gate_fails(proc, "unreadable or invalid JSONC")


class RetiredCoachToggleTests(GateTestCase):
    """#500: the retired COACH_DEV_*/COACH_QA_* keys are pattern drift."""

    def test_retired_keys_rejected_at_root_and_agent_layers(self) -> None:
        for key in ("COACH_DEV_*", "COACH_QA_*"):
            with self.subTest(layer="root", key=key):
                permission = valid_permission()
                permission[key] = "deny"
                proc = run_checker(build_repo(permission, {}))
                self.assert_gate_fails(proc, key, "unexpected")
            with self.subTest(layer="agent", key=key):
                rules = valid_agent_rules("coach")
                rules[key] = "allow"
                proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
                self.assert_gate_fails(proc, "coach.md", key)


class CoachServerTopologyTests(GateTestCase):
    """#500: the mcp COACH server set is exactly one enabled COACH_MAIN."""

    def test_extra_coach_server_fails(self) -> None:
        mcp = valid_mcp()
        mcp["COACH_DEV"] = dict(mcp["COACH_MAIN"])  # type: ignore[arg-type]
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(proc, "mcp COACH server set", "COACH_DEV")

    def test_coach_main_posture_wrong_fails(self) -> None:
        for mutation, fragment in (
            ("disabled", "enabled"),
            ("image", "coach:latest"),
        ):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                server = mcp["COACH_MAIN"]
                assert isinstance(server, dict)
                if mutation == "disabled":
                    server["enabled"] = False
                else:
                    server["command"] = [
                        "podman", "run", "-i", "--rm", "--pull=missing",
                        "ghcr.io/fpittelo/coach:dev",
                    ]
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, fragment)


class GitHubSecurityFlagPinTests(GateTestCase):
    """#252/MADR-0011 C8: the GITHUB_SECURITY flags are machine-pinned.

    Audit 2026-12-08: nothing asserted --read-only or the toolset set, so a
    config edit deleting either passed CI green.
    """

    def run_with_server(self, server: object) -> subprocess.CompletedProcess[str]:
        mcp = valid_mcp()
        if server is None:
            del mcp["GITHUB_SECURITY"]
        else:
            mcp["GITHUB_SECURITY"] = server
        return run_checker(build_repo(valid_permission(), {}, mcp=mcp))

    def server_with(
        self, command: list[str], enabled: bool = True
    ) -> dict[str, object]:
        server = valid_mcp()["GITHUB_SECURITY"]
        assert isinstance(server, dict)
        server["command"] = command
        server["enabled"] = enabled
        return server

    def test_missing_read_only_flag_fails(self) -> None:
        command = [arg for arg in GITHUB_SECURITY_COMMAND if arg != "--read-only"]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--read-only",
            "MADR-0011 C8",
        )

    def test_toolset_added_fails(self) -> None:
        command = [
            arg.replace(
                "--toolsets=code_security,secret_protection,dependabot",
                "--toolsets=code_security,secret_protection,dependabot,projects",
            )
            for arg in GITHUB_SECURITY_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--toolsets",
        )

    def test_toolset_dropped_fails(self) -> None:
        command = [
            arg.replace(
                "--toolsets=code_security,secret_protection,dependabot",
                "--toolsets=code_security,secret_protection",
            )
            for arg in GITHUB_SECURITY_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--toolsets",
        )

    def test_toolset_duplicate_entry_fails(self) -> None:
        command = [
            arg.replace(
                "--toolsets=code_security,secret_protection,dependabot",
                "--toolsets=code_security,code_security,secret_protection,dependabot",
            )
            for arg in GITHUB_SECURITY_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--toolsets",
        )

    def test_missing_toolsets_argument_fails(self) -> None:
        command = [
            arg
            for arg in GITHUB_SECURITY_COMMAND
            if not arg.startswith("--toolsets=")
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--toolsets",
        )

    def test_two_toolsets_arguments_fail(self) -> None:
        command = list(GITHUB_SECURITY_COMMAND) + [
            "--toolsets=code_security,secret_protection,dependabot"
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "--toolsets",
        )

    def test_wrong_binary_basename_fails(self) -> None:
        command = [
            arg.replace("github-mcp-server", "my-github-mcp-server")
            for arg in GITHUB_SECURITY_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_server(self.server_with(command)),
            "GITHUB_SECURITY",
            "github-mcp-server",
        )

    def test_disabled_server_fails(self) -> None:
        self.assert_gate_fails(
            self.run_with_server(
                self.server_with(list(GITHUB_SECURITY_COMMAND), enabled=False)
            ),
            "GITHUB_SECURITY",
            "enabled",
        )

    def test_removed_server_fails(self) -> None:
        self.assert_gate_fails(self.run_with_server(None), "GITHUB_SECURITY")

    def test_valid_config_passes(self) -> None:
        proc = self.run_with_server(
            self.server_with(list(GITHUB_SECURITY_COMMAND))
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_reordered_toolsets_pass(self) -> None:
        """Set equality, not string equality (anti-brittleness guard, M1)."""
        command = [
            arg.replace(
                "--toolsets=code_security,secret_protection,dependabot",
                "--toolsets=code_security,dependabot,secret_protection",
            )
            for arg in GITHUB_SECURITY_COMMAND
        ]
        proc = self.run_with_server(self.server_with(command))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )


class OpenRouterServerKeyTests(GateTestCase):
    """#510: the MCP server key is OPENROUTER (display name == config key).

    Tool IDs are namespaced by the key and permission globs are
    case-sensitive on Linux, so the key is load-bearing, not cosmetic.
    """

    def test_openrouter_server_present_passes(self) -> None:
        proc = run_checker(build_repo(valid_permission(), {}, mcp=valid_mcp()))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_openrouter_server_missing_or_lowercase_fails(self) -> None:
        for mutation in ("missing", "lowercase"):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                server = mcp.pop("OPENROUTER")
                if mutation == "lowercase":
                    mcp["openrouter"] = server
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, "OPENROUTER", "#510")


class ReviewerIssueToolsetPolicyTests(GateTestCase):
    """#526: reviewer `issues` read posture is machine-pinned (AC1-AC4, AC8).

    The `issues` toolset ships four write-capable tools on the pinned v2.2.0
    binary, so the toolset grant is only acceptable with the four tool-level
    denies after the namespace allow (last-match-wins) and no process-wide
    `--read-only` (which would strip the mandatory PR review tools).
    """

    def run_with_command(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        mcp = valid_mcp()
        server = mcp["GITHUB_CODE_REVIEWER"]
        assert isinstance(server, dict)
        server["command"] = command
        return run_checker(build_repo(valid_permission(), {}, mcp=mcp))

    def reviewer_rules_with(self, denies: tuple[str, ...]) -> dict[str, str]:
        """Reviewer rules carrying exactly the given deny keys, in order."""
        rules = valid_agent_rules("code-reviewer")
        for key in REVIEWER_DENY_KEYS:
            rules.pop(key, None)
        for key in denies:
            rules[key] = "deny"
        return rules

    # --- AC2/C2: exact reviewer toolset set -------------------------------

    def test_dropped_issues_toolset_fails(self) -> None:
        command = [
            arg.replace(
                "--toolsets=context,repos,pull_requests,issues",
                "--toolsets=context,repos,pull_requests",
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "--toolsets",
            "#526",
        )

    def test_extra_toolset_fails(self) -> None:
        command = [
            arg.replace(
                "--toolsets=context,repos,pull_requests,issues",
                "--toolsets=context,repos,pull_requests,issues,labels",
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--toolsets"
        )

    def test_missing_toolsets_argument_fails(self) -> None:
        command = [
            arg for arg in REVIEWER_COMMAND if not arg.startswith("--toolsets=")
        ]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--toolsets"
        )

    def test_two_toolsets_arguments_fail(self) -> None:
        command = list(REVIEWER_COMMAND) + [
            "--toolsets=context,repos,pull_requests,issues"
        ]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--toolsets"
        )

    def test_reordered_toolset_csv_passes(self) -> None:
        """Set equality, not string equality (anti-brittleness guard)."""
        command = [
            arg.replace(
                "--toolsets=context,repos,pull_requests,issues",
                "--toolsets=issues,pull_requests,repos,context",
            )
            for arg in REVIEWER_COMMAND
        ]
        proc = self.run_with_command(command)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    # --- AC4/C4: version and flag binding --------------------------------

    def test_features_flag_fails(self) -> None:
        command = list(REVIEWER_COMMAND) + ["--features=insights"]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--features"
        )

    def test_read_only_flag_fails(self) -> None:
        command = list(REVIEWER_COMMAND) + ["--read-only"]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--read-only"
        )

    def test_wrong_binary_basename_fails(self) -> None:
        command = [
            arg.replace("github-mcp-server", "my-github-mcp-server")
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "github-mcp-server"
        )

    def test_disabled_or_removed_server_fails(self) -> None:
        for mutation in ("disabled", "removed"):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                if mutation == "removed":
                    del mcp["GITHUB_CODE_REVIEWER"]
                else:
                    server = mcp["GITHUB_CODE_REVIEWER"]
                    assert isinstance(server, dict)
                    server["enabled"] = False
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, "GITHUB_CODE_REVIEWER")

    # --- AC1/C1 + AC3/C3: the four denies, only there, after the allow ----

    def test_each_missing_deny_fails(self) -> None:
        for key in REVIEWER_DENY_KEYS:
            with self.subTest(key=key):
                denies = tuple(k for k in REVIEWER_DENY_KEYS if k != key)
                proc = run_checker(
                    build_repo(
                        valid_permission(),
                        {"code-reviewer": self.reviewer_rules_with(denies)},
                    )
                )
                self.assert_gate_fails(proc, "code-reviewer.md", key)

    def test_wrong_deny_value_fails(self) -> None:
        for key in REVIEWER_DENY_KEYS:
            with self.subTest(key=key):
                rules = self.reviewer_rules_with(REVIEWER_DENY_KEYS)
                rules[key] = "allow"
                proc = run_checker(
                    build_repo(valid_permission(), {"code-reviewer": rules})
                )
                self.assert_gate_fails(proc, "code-reviewer.md", key)

    def test_reordered_denies_fail(self) -> None:
        swapped = (
            REVIEWER_DENY_KEYS[1],
            REVIEWER_DENY_KEYS[0],
            *REVIEWER_DENY_KEYS[2:],
        )
        proc = run_checker(
            build_repo(
                valid_permission(),
                {"code-reviewer": self.reviewer_rules_with(swapped)},
            )
        )
        self.assert_gate_fails(proc, "code-reviewer.md", "order")

    def test_deny_before_namespace_allow_fails(self) -> None:
        """Fail-closed ordering: denies must follow the namespace allow."""
        rules = self.reviewer_rules_with(REVIEWER_DENY_KEYS)
        denies = {key: rules.pop(key) for key in REVIEWER_DENY_KEYS}
        reordered: dict[str, str] = {}
        for key, value in rules.items():
            if key == "GITHUB_CODE_REVIEWER_*":
                reordered.update(denies)
            reordered[key] = value
        proc = run_checker(
            build_repo(valid_permission(), {"code-reviewer": reordered})
        )
        self.assert_gate_fails(proc, "code-reviewer.md", "order")

    def test_deny_in_another_agent_fails(self) -> None:
        rules = valid_agent_rules("architect")
        rules[REVIEWER_DENY_KEYS[0]] = "deny"
        proc = run_checker(build_repo(valid_permission(), {"architect": rules}))
        self.assert_gate_fails(proc, "architect.md", REVIEWER_DENY_KEYS[0])

    def test_root_level_tool_specific_key_fails(self) -> None:
        permission = valid_permission()
        permission[REVIEWER_DENY_KEYS[0]] = "deny"
        proc = run_checker(build_repo(permission, {}))
        self.assert_gate_fails(proc, REVIEWER_DENY_KEYS[0], "unexpected")

    def test_unknown_reviewer_tool_key_fails(self) -> None:
        rules = self.reviewer_rules_with(REVIEWER_DENY_KEYS)
        rules["GITHUB_CODE_REVIEWER_issue_close"] = "deny"
        proc = run_checker(build_repo(valid_permission(), {"code-reviewer": rules}))
        self.assert_gate_fails(proc, "code-reviewer.md", "issue_close")

    def test_valid_reviewer_policy_passes(self) -> None:
        proc = run_checker(build_repo(valid_permission(), {}))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )


class CoachDoctrineSsotTest(unittest.TestCase):
    """#494: the skill is the doctrine SSOT; the agent only delegates to it."""

    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8")

    @staticmethod
    def body_of(agent_text: str) -> str:
        """Return the agent body after the YAML frontmatter block."""
        return agent_text.split("---", 2)[2]

    def test_skill_separates_methodology_from_personal_defaults(self) -> None:
        text = self.read(COACH_SKILL)
        part_a = "## Part A — Immutable Coaching Methodology"
        part_b = "## Part B — Frederic's Standing Personal Defaults"
        self.assertIn(part_a, text)
        self.assertIn(part_b, text)
        self.assertLess(text.index(part_a), text.index(part_b))

    def test_skill_retains_home_rule_6_and_live_server_name(self) -> None:
        text = self.read(COACH_SKILL)
        for fragment in (
            "NEVER use Percentage of FTP",
            "intervals_get_sport_settings",
            "Warm-up",
            "Work Intervals",
            "Recovery / Rest Periods",
            "Wind-down / Cool-down",
            "COACH_MAIN",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)
        self.assertNotIn("coach_mcp", text)

    def test_skill_retains_personal_defaults(self) -> None:
        text = self.read(COACH_SKILL)
        for fragment in (
            "Mondays and Wednesdays",
            "Natural Cadence",
            "RoboPacer",
            "Kettlebell",
        ):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, text)

    def test_agent_wrapper_delegates_and_drops_duplicated_doctrine(self) -> None:
        body = self.body_of(self.read(COACH_AGENT))
        self.assertIn('skill({ id: "coach" })', body)
        self.assertIn("kis-yagni", body)
        for heading in (
            "Mandatory Core Coaching Principles",
            "Weekly Rhythm Blueprint",
            "Banister Model",
            "Response Format Blueprint",
            "Intervals.icu MCP Tool Capabilities",
        ):
            with self.subTest(heading=heading):
                self.assertNotIn(heading, body)


class RealRepositoryTests(unittest.TestCase):
    """Positive control: the real repository satisfies the invariant."""

    def test_real_repo_satisfies_namespace_invariant(self) -> None:
        proc = run_checker(REPO_ROOT)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
