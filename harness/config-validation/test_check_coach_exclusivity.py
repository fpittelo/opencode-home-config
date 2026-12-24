#!/usr/bin/env python3
"""Regression tests for check_coach_exclusivity.py (namespace-exclusivity gate).

stdlib unittest only: no pytest, no third-party imports. Each case runs the
checker as a subprocess against a throwaway repository tree (tempfile), so
exit codes and failure context are covered end to end.

The checker enforces the namespace-exclusivity permission invariant for every
governed MCP namespace — global default-deny baseline in opencode.jsonc,
explicit per-agent restatement in agents/*.md, and "allow" reserved to the
designated whitelist agents:

  INTERVALS_*       key INTERVALS_*, allow only coach.md (#150 AC1-AC3;
                    renamed from COACH_MAIN by #586 — the single INTERVALS
                    server on coach:latest and no COACH server name or
                    permission key may remain; the COACH_DEV_*/COACH_QA_*
                    toggle keys retired, #500)
  BROWSER_*         key BROWSER_*, allow only developer.md + devops.md
                    (#207 AC3, MADR-0009)
  openrouter_*      key OPENROUTER_*, allow only architect.md + coach.md
                    (#365, MADR-0008 — audit finding D2; key case renamed
                    from openrouter_* by #510 — the key IS the /mcps display
                    name and the tool namespace, case-sensitive on Linux)
  GITHUB_CODE_REVIEWER_* key GITHUB_CODE_REVIEWER_*, allow only
                    code-reviewer.md (#365, MADR-0008 — audit finding D2)
  GITHUB_OAUTH_*    key GITHUB_OAUTH_*, allow architect.md, cyber-security.md,
                    developer.md, devops.md, scrum-master.md (#573/MADR-0035,
                    five-agent access #576/MADR-0036 — OAuth server; rule
                    order after GITHUB_* for both governed GitHub namespaces,
                    ordered per-agent tool denies bound to the committed inventory
                    and classification table (v2.4.2 baseline), last-match-wins resolution, exact argv and
                    empty-override environment pinned)

#581 (MADR-0037) step 2: GITHUB stays present with enabled: false as the
rollback entry (removed entry, enabled: true and a missing key each fail);
GITHUB_SECURITY is retired — absent by prefix from the mcp block, the root
permission object and every agent front-matter (wildcard and tool-level keys
included); no agent file carries a `GITHUB_*: allow` rule; the gate and
fixture server set is exactly the three remaining GitHub servers (GITHUB,
GITHUB_CODE_REVIEWER, GITHUB_OAUTH — a fourth entry fails); and representative
`GITHUB_<tool>` IDs resolve to deny for every agent.

Cases are parametrized over all governed namespaces (subTest) against a combined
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

The GITHUB_CODE_REVIEWER write-surface reduction is pinned the same way (#528
Option 1, #563, MADR-0022 addendum 2026-12-17): the server exists enabled,
launches ``github-mcp-server``, carries exactly one ``--toolsets=`` whose SET
equals {context, repos, pull_requests, issues} (a reordered CSV passes; a
dropped ``issues`` fails), carries exactly one ``--exclude-tools=`` whose SET
equals the 16-name non-review write deny set (set equality; reorder passes,
missing/extra/duplicate/typo fails by set AND by effect), carries none of
``--features``, ``--read-only`` or ``--lockdown-mode``, and exactly fifteen
ordered tool denies exist ONLY in code-reviewer.md, after the
``GITHUB_CODE_REVIEWER_*: allow`` line and in that exact order
(last-match-wins) while both formal review-write tools remain allowed. The
tool-name-only inventory fixture is bound to the install.sh pin, the configured
toolset set, and the gate deny/exclude set. Negative cases cover each missing
deny, a wrong value, reordering, a deny before the allow, a deny in another
agent, a root-level tool-specific key, an unknown reviewer tool key, every
exclude/flag/toolset mutation, fixture pin/toolset/exclude mismatch, and a
simulated new upstream write missing from the deny set.

The #494 contract pins the coach doctrine split: ``skills/coach/SKILL.md`` is
the single coaching SSOT (Part A immutable methodology vs Part B Frederic's
standing personal defaults), and ``agents/coach.md`` only delegates to it
(mandatory ``coach`` skill activation, zero duplicated doctrine).

Run:
    python3 harness/config-validation/test_check_coach_exclusivity.py
"""
from __future__ import annotations

import copy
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
    # #586: renamed from COACH_MAIN/COACH_* to INTERVALS/INTERVALS_*.
    "INTERVALS": (
        ("INTERVALS_*",),
        ("coach.md",),
    ),
    "BROWSER": (
        ("BROWSER_*",),
        ("developer.md", "devops.md"),
    ),
    "OPENROUTER": (
        ("OPENROUTER_*",),
        ("architect.md", "coach.md"),
    ),
    "GITHUB_CODE_REVIEWER": (
        ("GITHUB_CODE_REVIEWER_*",),
        ("code-reviewer.md",),
    ),
    # #573 (MADR-0035) / #576 (MADR-0036): OAuth server — five-agent access.
    "GITHUB_OAUTH": (
        ("GITHUB_OAUTH_*",),
        (
            "architect.md",
            "cyber-security.md",
            "developer.md",
            "devops.md",
            "scrum-master.md",
        ),
    ),
}

# #576 (MADR-0036) / #592 (MADR-0038) / #646 (MADR-0039): ordered GITHUB_OAUTH
# tool deny table (4 / 13 / 16). The two formal-review tools
# (add_comment_to_pending_review, pull_request_review_write) are denied for all
# five OAuth agents, preserving formal reviews exclusively with @devfpittelo
# through GITHUB_CODE_REVIEWER.
GITHUB_OAUTH_DENY_TOOLS = {
    "architect": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "developer": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "devops": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "scrum-master": (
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
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "cyber-security": (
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
        "add_comment_to_pending_review",
        "pull_request_review_write",
        "issue_write",
        "sub_issue_write",
        "update_issue_status",
    ),
}
GITHUB_OAUTH_DENY_KEYS = {
    agent: tuple(f"GITHUB_OAUTH_{tool}" for tool in tools)
    for agent, tools in GITHUB_OAUTH_DENY_TOOLS.items()
}

# #573 (MADR-0035): exact GITHUB_OAUTH argv and empty-override environment
# (C1/C2). The scope set is the AC3 proposal, pinned until the operator
# decision changes it deliberately in the fixture and this constant.
GITHUB_OAUTH_COMMAND = (
    "{env:HOME}/.local/bin/github-mcp-server",
    "stdio",
    "--oauth-scopes=repo,read:org",
)
GITHUB_OAUTH_ENVIRONMENT = {"GITHUB_PERSONAL_ACCESS_TOKEN": ""}
GITHUB_OAUTH_FORBIDDEN_FLAGS = (
    "--oauth-client-id",
    "--oauth-client-secret",
    "--oauth-callback-port",
    "--read-only",
    "--toolsets",
    "--features",
    "--log-file",
    "--enable-command-logging",
)
GITHUB_SERVERS_FIXTURE_REL = (
    Path("harness") / "config-validation" / "github-mcp-servers.json"
)

# #635 (MADR-0043): official Intervals.icu MCP Connector fixture mirror.
INTERVALS_FIXTURE_REL = (
    Path("harness") / "config-validation" / "intervals-mcp-tool-classification.json"
)
INTERVALS_SERVER_URL = "https://mcp.intervals.icu/mcp"
INTERVALS_SNAPSHOT_DATE = "2026-12-23"
INTERVALS_READ_TOOLS = (
    "get_readiness",
    "get_week_review",
    "get_month_review",
    "get_year_review",
    "get_fitness",
    "get_totals",
    "get_wellness",
    "list_activities",
    "get_activity",
    "get_activity_streams",
    "get_best_efforts",
    "get_sft_analysis",
    "get_plan",
    "preview_workout",
    "get_orientation",
    "get_custom_items",
    "get_workout_library",
    "get_coaching_file",
    "get_status",
)
INTERVALS_WRITE_TOOLS = (
    "schedule_workout",
    "update_planned_workout",
    "schedule_calendar_event",
    "update_calendar_event",
    "log_wellness",
    "update_activity",
    "add_activity_comment",
    "log_activity",
    "save_workout_to_library",
)
INTERVALS_DELETE_TOOLS = (
    "delete_activity",
    "delete_duplicate_activities",
    "delete_planned_event",
    "delete_library_item",
)
INTERVALS_ADMIN_TOOLS = (
    "apply_calendar_changes",
    "apply_training_plan",
    "create_training_plan",
    "update_sport_settings",
    "update_activity_type_settings",
    "update_weekly_availability",
    "rename_library_folder",
    "update_library_workout",
    "save_to_coaching_file",
    "assign_gear_to_activities",
    "disconnect",
    "send_feedback",
)
INTERVALS_ALLOW_TOOLS = INTERVALS_READ_TOOLS + INTERVALS_WRITE_TOOLS
INTERVALS_DENY_TOOLS = INTERVALS_DELETE_TOOLS + INTERVALS_ADMIN_TOOLS
INTERVALS_ALLOW_KEYS = tuple(f"INTERVALS_{tool}" for tool in INTERVALS_ALLOW_TOOLS)
INTERVALS_DENY_KEYS = tuple(f"INTERVALS_{tool}" for tool in INTERVALS_DENY_TOOLS)
INTERVALS_CLASS_MAP = {
    **{tool: "read" for tool in INTERVALS_READ_TOOLS},
    **{tool: "write" for tool in INTERVALS_WRITE_TOOLS},
    **{tool: "delete" for tool in INTERVALS_DELETE_TOOLS},
    **{tool: "admin" for tool in INTERVALS_ADMIN_TOOLS},
}

# Namespace -> agent file -> required tool-level permission keys beyond the
# namespace wildcard (governed partial-allow posture, #252/MADR-0011 C3,
# #311/MADR-0014). Both postures retired with their servers (MADR-0022):
# GITHUB_ACTIONS (#401) moved to the gh CLI under the bash tiers gate,
# GITHUB_PROJECTS (#400) retired with the Projects v2 namespace.
PARTIAL_ALLOW_CASES = {}

# #526/#528 (MADR-0022 addenda 2026-12-13 / 2026-12-17): the reviewer server
# exposes exactly these four toolsets, with one 16-name --exclude-tools process
# layer mirroring the ordered permission denies.
REVIEWER_TOOLSETS = ("context", "repos", "pull_requests", "issues")
REVIEWER_REVIEW_WRITE_TOOLS = (
    "pull_request_review_write",
    "add_comment_to_pending_review",
)
# Single ordered non-review write deny/exclude set (#528 Option 1, #563).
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
REVIEWER_DENY_KEYS = tuple(
    f"GITHUB_CODE_REVIEWER_{tool}" for tool in REVIEWER_DENY_TOOLS
)
REVIEWER_EXCLUDE_ARG = "--exclude-tools=" + ",".join(REVIEWER_DENY_TOOLS)
REVIEWER_COMMAND = (
    "{env:HOME}/.local/bin/github-mcp-server",
    "stdio",
    "--toolsets=context,repos,pull_requests,issues",
    REVIEWER_EXCLUDE_ARG,
)
# v2.4.2-measured tool-name-only inventory (45 tools = 27 read + 2
# review-write + 16 non-review write). No schema/description snapshots.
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
REVIEWER_INVENTORY_REL = Path("harness") / "config-validation" / "reviewer-tool-inventory.json"
CLASSIFICATION_REL = (
    Path("harness") / "config-validation" / "github-mcp-tool-classification.json"
)
FIVE_OAUTH_AGENTS = (
    "architect",
    "cyber-security",
    "developer",
    "devops",
    "scrum-master",
)
DEFAULT_TOOLS = tuple(
    sorted(
        set(REVIEWER_TOOLS)
        | {"assign_copilot_to_issue", "request_copilot_review", "search_users"}
    )
)
REVIEWER_COMMAND_TOOLS = tuple(
    sorted(set(REVIEWER_TOOLS) - set(REVIEWER_DENY_TOOLS))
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


def valid_permission() -> dict[str, object]:
    """Global baseline: every canonical key of every namespace denied."""
    permission: dict[str, object] = {}
    for keys, _ in NAMESPACE_CASES.values():
        for key in keys:
            permission[key] = "deny"
    # #635 (MADR-0043 D2): root MCP resource denies for INTERVALS.
    permission["opencode_list_mcp_resources"] = {
        "HOSTINGER": "deny",
        "INTERVALS": "deny",
    }
    permission["opencode_read_mcp_resource"] = {
        "HOSTINGER:*": "deny",
        "INTERVALS:*": "deny",
    }
    return permission


def valid_agent_rules(name: str) -> dict[str, str]:
    """Per-agent posture: allow iff whitelist agent, plus partial-allow keys."""
    # #581 (MADR-0037): GITHUB is disabled; every agent denies GITHUB_* and
    # the governed GitHub namespace rules follow it (last-match-wins order).
    rules: dict[str, str] = {"GITHUB_*": "deny"}
    for keys, allow_agents in NAMESPACE_CASES.values():
        if keys == ("INTERVALS_*",):
            # #635 (MADR-0043 D2): @coach has an explicit tool allow-list and
            # ordered denies (no wildcard); other agents keep wildcard deny.
            if f"{name}.md" in allow_agents:
                for key in INTERVALS_ALLOW_KEYS:
                    rules[key] = "allow"
                for key in INTERVALS_DENY_KEYS:
                    rules[key] = "deny"
            else:
                rules["INTERVALS_*"] = "deny"
            continue
        value = "allow" if f"{name}.md" in allow_agents else "deny"
        for key in keys:
            rules[key] = value
    # #576: the OAuth tool-level denies follow the GITHUB_OAUTH_* allow in
    # table order (last-match-wins).
    for key in GITHUB_OAUTH_DENY_KEYS.get(name, ()):
        rules[key] = "deny"
    for partials in PARTIAL_ALLOW_CASES.values():
        partial = partials.get(f"{name}.md")
        if partial:
            rules.update(partial)
    # #526: the reviewer tool-level denies follow the namespace wildcard.
    if f"{name}.md" == "code-reviewer.md":
        for key in REVIEWER_DENY_KEYS:
            rules[key] = "deny"
    return rules


def valid_intervals_fixture() -> dict[str, object]:
    """Canonical 44-tool INTERVALS classification fixture (#635)."""
    rows: dict[str, dict[str, str]] = {}
    for tool in INTERVALS_ALLOW_TOOLS:
        rows[tool] = {"class": INTERVALS_CLASS_MAP[tool], "coach": "allow"}
    for tool in INTERVALS_DENY_TOOLS:
        rows[tool] = {"class": INTERVALS_CLASS_MAP[tool], "coach": "deny"}
    return {
        "server": "INTERVALS",
        "snapshot_date": INTERVALS_SNAPSHOT_DATE,
        "snapshot_tool_count": 44,
        "unknown_disposition": "deny",
        "agent": "coach",
        "coach_star_policy": "deny",
        "tools": rows,
    }


def valid_mcp() -> dict[str, object]:
    """Canonical MCP topology: INTERVALS, disabled GITHUB rollback entry,
    reviewer, GITHUB_OAUTH, OpenRouter (#581/MADR-0037: GITHUB_SECURITY retired)."""
    return {
        "GITHUB": {
            "type": "local",
            "command": [
                "{env:HOME}/.local/bin/github-mcp-server",
                "stdio",
            ],
            "environment": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "{env:GITHUB_PERSONAL_ACCESS_TOKEN}"
            },
            "enabled": False,
        },
        # #635 (MADR-0043 D1): official remote Intervals.icu MCP Connector.
        "INTERVALS": {
            "type": "remote",
            "url": INTERVALS_SERVER_URL,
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
        # #573 (MADR-0035): OAuth login on the pinned binary; in-memory
        # token only, empty override keeps the inherited PAT from taking over.
        "GITHUB_OAUTH": {
            "type": "local",
            "command": list(GITHUB_OAUTH_COMMAND),
            "environment": dict(GITHUB_OAUTH_ENVIRONMENT),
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


def valid_reviewer_fixture() -> dict[str, object]:
    """Canonical v2.4.2 tool-name-only inventory fixture covering three commands."""
    return {
        "mcp_version": "2.4.2",
        "commands": {
            "GITHUB": list(DEFAULT_TOOLS),
            "GITHUB_CODE_REVIEWER": list(REVIEWER_COMMAND_TOOLS),
            "GITHUB_OAUTH": list(DEFAULT_TOOLS),
        },
        "toolsets": list(REVIEWER_TOOLSETS),
        "tools": list(REVIEWER_TOOLS),
        "review_write_tools": list(REVIEWER_REVIEW_WRITE_TOOLS),
        "non_review_write_set": list(REVIEWER_DENY_TOOLS),
        "exclude_tools": list(REVIEWER_DENY_TOOLS),
    }


def valid_classification() -> dict[str, object]:
    """Canonical per-tool classification table (#592 AC3)."""
    reviewer_allow = set(REVIEWER_TOOLS) - set(REVIEWER_DENY_TOOLS)
    rows: dict[str, dict[str, object]] = {}
    for tool in sorted(DEFAULT_TOOLS):
        allowed = [
            agent
            for agent in FIVE_OAUTH_AGENTS
            if tool not in GITHUB_OAUTH_DENY_TOOLS[agent]
        ]
        if tool not in REVIEWER_TOOLS:
            reviewer = "unavailable"
        elif tool in reviewer_allow:
            reviewer = "allow"
        else:
            reviewer = "deny"
        rows[tool] = {"allowed_agents": allowed, "reviewer": reviewer}
    return {
        "agents": list(FIVE_OAUTH_AGENTS),
        "reviewer_agent": "code-reviewer",
        "unknown_disposition": "deny",
        "tools": rows,
    }


def valid_github_servers_fixture() -> dict[str, object]:
    """Canonical command+environment fixture (#573 AC1/AC2)."""
    mcp = valid_mcp()
    servers: dict[str, object] = {}
    for name in (
        "GITHUB",
        "GITHUB_CODE_REVIEWER",
        "GITHUB_OAUTH",
    ):
        server = mcp[name]
        assert isinstance(server, dict)
        servers[name] = {
            "command": list(server["command"]),  # type: ignore[arg-type]
            "environment": dict(server["environment"]),  # type: ignore[arg-type]
        }
    return {"servers": servers}


def build_repo(
    permission: dict[str, object],
    agent_rules: dict[str, dict[str, str]],
    config_text: str | None = None,
    mcp: dict[str, object] | None = None,
    reviewer_fixture: dict[str, object] | None = None,
    reviewer_fixture_text: str | None = None,
    classification: dict[str, object] | None = None,
    classification_text: str | None = None,
    servers_fixture: dict[str, object] | None = None,
    servers_fixture_text: str | None = None,
    intervals_fixture: dict[str, object] | None = None,
    intervals_fixture_text: str | None = None,
) -> Path:
    """Materialize a throwaway repo (opencode.jsonc + agents/ + fixture) and return it."""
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
    inventory_path = root / REVIEWER_INVENTORY_REL
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    if reviewer_fixture_text is not None:
        inventory_path.write_text(reviewer_fixture_text, encoding="utf-8")
    else:
        fixture = (
            valid_reviewer_fixture()
            if reviewer_fixture is None
            else reviewer_fixture
        )
        inventory_path.write_text(
            json.dumps(fixture, indent=2) + "\n", encoding="utf-8"
        )
    servers_path = root / GITHUB_SERVERS_FIXTURE_REL
    if servers_fixture_text is not None:
        servers_path.write_text(servers_fixture_text, encoding="utf-8")
    else:
        servers = (
            valid_github_servers_fixture()
            if servers_fixture is None
            else servers_fixture
        )
        servers_path.write_text(
            json.dumps(servers, indent=2) + "\n", encoding="utf-8"
        )
    classification_path = root / CLASSIFICATION_REL
    if classification_text is not None:
        classification_path.write_text(classification_text, encoding="utf-8")
    else:
        table = (
            valid_classification()
            if classification is None
            else classification
        )
        classification_path.write_text(
            json.dumps(table, indent=2) + "\n", encoding="utf-8"
        )
    intervals_path = root / INTERVALS_FIXTURE_REL
    intervals_path.parent.mkdir(parents=True, exist_ok=True)
    if intervals_fixture_text is not None:
        intervals_path.write_text(intervals_fixture_text, encoding="utf-8")
    else:
        fixture = (
            valid_intervals_fixture()
            if intervals_fixture is None
            else intervals_fixture
        )
        intervals_path.write_text(
            json.dumps(fixture, indent=2) + "\n", encoding="utf-8"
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
    """#500/#586: the retired COACH_* keys are rejected alongside INTERVALS_*."""

    def test_retired_keys_rejected_at_root_and_agent_layers(self) -> None:
        for key in ("COACH_DEV_*", "COACH_QA_*", "COACH_MAIN_*"):
            with self.subTest(layer="root", key=key):
                permission = valid_permission()
                permission[key] = "deny"
                proc = run_checker(build_repo(permission, {}))
                self.assert_gate_fails(proc, key, "retired")
            with self.subTest(layer="agent", key=key):
                rules = valid_agent_rules("coach")
                rules[key] = "allow"
                proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
                self.assert_gate_fails(proc, "coach.md", key, "retired")


class CoachServerTopologyTests(GateTestCase):
    """#500/#586: the mcp Coach server set is exactly one enabled INTERVALS."""

    def test_extra_coach_server_fails(self) -> None:
        mcp = valid_mcp()
        mcp["INTERVALS_DEV"] = dict(mcp["INTERVALS"])  # type: ignore[arg-type]
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(proc, "mcp Coach server set", "INTERVALS_DEV")

    def test_old_coach_server_key_alongside_intervals_fails(self) -> None:
        mcp = valid_mcp()
        mcp["COACH_MAIN"] = dict(mcp["INTERVALS"])  # type: ignore[arg-type]
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(proc, "COACH_MAIN", "COACH", "cannot coexist")

    def test_coach_server_renamed_back_fails(self) -> None:
        mcp = valid_mcp()
        mcp["COACH_MAIN"] = mcp.pop("INTERVALS")
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(
            proc, "COACH_MAIN", "mcp Coach server set", "INTERVALS"
        )

    def test_coach_main_posture_wrong_fails(self) -> None:
        for mutation, fragment in (
            ("disabled", "enabled"),
            ("container", "forbidden key"),
        ):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                server = mcp["INTERVALS"]
                assert isinstance(server, dict)
                if mutation == "disabled":
                    server["enabled"] = False
                else:
                    server["command"] = [
                        "podman", "run", "-i", "--rm", "--pull=missing",
                        "ghcr.io/fpittelo/coach:latest",
                    ]
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, fragment)


class IntervalsOfficialConnectorTests(GateTestCase):
    """#635 (MADR-0043): official remote INTERVALS connector + explicit policy."""

    def test_remote_entry_mutations_fail(self) -> None:
        mutations = (
            "type",
            "url",
            "enabled",
            "command",
            "environment",
            "oauth",
            "headers",
            "missing-url",
        )
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                server = mcp["INTERVALS"]
                assert isinstance(server, dict)
                if mutation == "type":
                    server["type"] = "local"
                elif mutation == "url":
                    server["url"] = "https://example.invalid/mcp"
                elif mutation == "enabled":
                    server["enabled"] = False
                elif mutation == "command":
                    server["command"] = ["podman", "run", "coach:latest"]
                elif mutation == "environment":
                    server["environment"] = {"INTERVALS_API_KEY": "{env:INTERVALS_API_KEY}"}
                elif mutation == "oauth":
                    server["oauth"] = {"client_id": "x"}
                elif mutation == "headers":
                    server["headers"] = {"Authorization": "Bearer x"}
                elif mutation == "missing-url":
                    del server["url"]
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, "INTERVALS")

    def test_container_reappearance_fails(self) -> None:
        mcp = valid_mcp()
        mcp["INTERVALS"] = {
            "type": "local",
            "command": [
                "podman", "run", "-i", "--rm", "--pull=missing",
                "-e", "INTERVALS_API_KEY", "-e", "INTERVALS_ATHLETE_ID",
                "ghcr.io/fpittelo/coach:latest",
            ],
            "environment": {
                "INTERVALS_API_KEY": "{env:INTERVALS_API_KEY}",
                "INTERVALS_ATHLETE_ID": "{env:INTERVALS_ATHLETE_ID}",
            },
            "enabled": True,
        }
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(
            proc, "forbidden key", "type must be 'remote'", "INTERVALS_API_KEY"
        )

    def test_retired_secret_names_in_config_or_agent_fail(self) -> None:
        config = (
            json.dumps(
                {"permission": valid_permission(), "mcp": valid_mcp()}, indent=2
            )
            + "\n// INTERVALS_API_KEY is retired\n"
        )
        proc = run_checker(build_repo(valid_permission(), {}, config_text=config))
        self.assert_gate_fails(proc, "retired secret name", "INTERVALS_API_KEY")

        root = build_repo(valid_permission(), {})
        coach = root / "agents" / "coach.md"
        coach.write_text(
            coach.read_text(encoding="utf-8") + "\nINTERVALS_ATHLETE_ID\n",
            encoding="utf-8",
        )
        proc = run_checker(root)
        self.assert_gate_fails(proc, "retired secret name", "INTERVALS_ATHLETE_ID")

    def test_resource_deny_removal_or_allow_fails(self) -> None:
        for action, resource in (
            ("opencode_list_mcp_resources", "INTERVALS"),
            ("opencode_read_mcp_resource", "INTERVALS:*"),
        ):
            for mutation in ("missing", "allow"):
                with self.subTest(action=action, mutation=mutation):
                    permission = copy.deepcopy(valid_permission())
                    mapping = permission[action]
                    assert isinstance(mapping, dict)
                    if mutation == "missing":
                        del mapping[resource]
                    else:
                        mapping[resource] = "allow"
                    proc = run_checker(build_repo(permission, {}))
                    self.assert_gate_fails(proc, action, resource)

    def test_intervals_skill_rule_fails(self) -> None:
        permission = copy.deepcopy(valid_permission())
        permission["skill"] = {"INTERVALS:*": "deny"}
        proc = run_checker(build_repo(permission, {}))
        self.assert_gate_fails(proc, "unexpected INTERVALS skill rule", "INTERVALS:*")

    def test_coach_wildcard_allow_or_deny_fails(self) -> None:
        for value in ("allow", "deny"):
            with self.subTest(value=value):
                rules = valid_agent_rules("coach")
                rules["INTERVALS_*"] = value
                proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
                self.assert_gate_fails(
                    proc, "coach.md", "'INTERVALS_*' wildcard is forbidden"
                )

    def test_coach_unknown_tool_rule_fails(self) -> None:
        rules = valid_agent_rules("coach")
        rules["INTERVALS_unknown_tool"] = "allow"
        proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
        self.assert_gate_fails(proc, "coach.md", "INTERVALS_unknown_tool")

    def test_missing_allow_or_deny_rule_fails(self) -> None:
        for key in (INTERVALS_ALLOW_KEYS[0], INTERVALS_DENY_KEYS[0]):
            with self.subTest(key=key):
                rules = valid_agent_rules("coach")
                del rules[key]
                proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
                self.assert_gate_fails(proc, "coach.md", key)

    def test_misordered_allow_deny_rules_fail(self) -> None:
        rules = valid_agent_rules("coach")
        first_allow = INTERVALS_ALLOW_KEYS[0]
        value = rules.pop(first_allow)
        rules[first_allow] = value
        proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
        self.assert_gate_fails(proc, "coach.md", first_allow, "after the allow-list")

        rules = valid_agent_rules("coach")
        deny0, deny1 = INTERVALS_DENY_KEYS[0], INTERVALS_DENY_KEYS[1]
        swapped: dict[str, str] = {}
        for key, val in rules.items():
            if key == deny0:
                continue
            if key == deny1:
                swapped[deny1] = val
                swapped[deny0] = rules[deny0]
                continue
            swapped[key] = val
        proc = run_checker(build_repo(valid_permission(), {"coach": swapped}))
        self.assert_gate_fails(proc, "coach.md", "deny order violated")

    def test_other_agent_intervals_tool_allow_fails(self) -> None:
        rules = valid_agent_rules("architect")
        rules["INTERVALS_get_readiness"] = "allow"
        proc = run_checker(build_repo(valid_permission(), {"architect": rules}))
        self.assert_gate_fails(proc, "architect.md", "INTERVALS_get_readiness")

    def test_fixture_drift_fails(self) -> None:
        base = valid_intervals_fixture()
        rows = base["tools"]
        assert isinstance(rows, dict)
        mutations: list[tuple[str, dict[str, object], str]] = []
        f = copy.deepcopy(base)
        del f["tools"]["get_readiness"]  # type: ignore[index]
        mutations.append(("missing-tool", f, "missing live INTERVALS tool"))
        f = copy.deepcopy(base)
        f["tools"]["new_tool"] = {"class": "read", "coach": "allow"}  # type: ignore[index]
        mutations.append(("extra-tool", f, "new_tool"))
        f = copy.deepcopy(base)
        f["tools"]["get_readiness"]["class"] = "write"  # type: ignore[index]
        mutations.append(("wrong-class", f, "class must be 'read'"))
        f = copy.deepcopy(base)
        f["tools"]["delete_activity"]["coach"] = "allow"  # type: ignore[index]
        mutations.append(("wrong-coach", f, "coach disposition must be 'deny'"))
        f = copy.deepcopy(base)
        f["snapshot_date"] = "2026-12-22"
        mutations.append(("snapshot-date", f, "snapshot_date"))
        f = copy.deepcopy(base)
        f["snapshot_tool_count"] = 43
        mutations.append(("snapshot-count", f, "snapshot_tool_count"))
        f = copy.deepcopy(base)
        f["unknown_disposition"] = "allow"
        mutations.append(("unknown-disposition", f, "unknown_disposition"))
        f = copy.deepcopy(base)
        f["coach_star_policy"] = "allow"
        mutations.append(("coach-star-policy", f, "coach_star_policy"))
        for name, fixture, fragment in mutations:
            with self.subTest(mutation=name):
                proc = run_checker(
                    build_repo(valid_permission(), {}, intervals_fixture=fixture)
                )
                self.assert_gate_fails(proc, fragment)
        proc = run_checker(
            build_repo(
                valid_permission(),
                {},
                intervals_fixture_text='{"server":"INTERVALS","tools":{"a":{"class":"read","coach":"allow"},"a":{"class":"read","coach":"allow"}}}',
            )
        )
        self.assert_gate_fails(proc, "duplicate fixture key")

    def test_fixture_binding_between_agent_rules_and_fixture(self) -> None:
        fixture = copy.deepcopy(valid_intervals_fixture())
        fixture["tools"]["get_readiness"]["coach"] = "deny"  # type: ignore[index]
        proc = run_checker(
            build_repo(valid_permission(), {}, intervals_fixture=fixture)
        )
        self.assert_gate_fails(
            proc, "INTERVALS_get_readiness", "bidirectional fixture binding"
        )


class GitHubDisabledAndRetirementTests(GateTestCase):
    """#581 (MADR-0037): disabled GITHUB rollback entry and retired namespace.

    The gate asserts GITHUB exists with enabled exactly false, no agent
    carries a GITHUB_*: allow rule, GITHUB_SECURITY is absent by prefix from
    the mcp block, root permissions and agent front-matter, the GitHub server
    set and fixture hold exactly the three remaining servers, and
    representative GITHUB_<tool> IDs resolve to deny for every agent.
    """

    def test_valid_step_two_config_passes(self) -> None:
        proc = run_checker(build_repo(valid_permission(), {}))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_github_entry_mutations_fail(self) -> None:
        for mutation in ("removed", "enabled-true", "missing-enabled"):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                if mutation == "removed":
                    del mcp["GITHUB"]
                else:
                    server = mcp["GITHUB"]
                    assert isinstance(server, dict)
                    if mutation == "enabled-true":
                        server["enabled"] = True
                    else:
                        del server["enabled"]
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, "GITHUB", "enabled")

    def test_retired_security_server_re_added_fails(self) -> None:
        mcp = valid_mcp()
        mcp["GITHUB_SECURITY"] = {
            "type": "local",
            "command": [
                "{env:HOME}/.local/bin/github-mcp-server",
                "stdio",
                "--toolsets=code_security,secret_protection,dependabot",
                "--read-only",
            ],
            "environment": {
                "GITHUB_PERSONAL_ACCESS_TOKEN": "{env:GITHUB_PERSONAL_ACCESS_TOKEN}"
            },
            "enabled": True,
        }
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(proc, "GITHUB_SECURITY", "retired")

    def test_retired_security_root_key_fails(self) -> None:
        permission = valid_permission()
        permission["GITHUB_SECURITY_*"] = "deny"
        proc = run_checker(build_repo(permission, {}))
        self.assert_gate_fails(proc, "GITHUB_SECURITY_*", "retired")

    def test_retired_security_agent_keys_fail(self) -> None:
        for key in (
            "GITHUB_SECURITY_*",
            "GITHUB_SECURITY_list_secret_scanning_alerts",
        ):
            with self.subTest(key=key):
                rules = valid_agent_rules("cyber-security")
                rules[key] = "allow"
                proc = run_checker(
                    build_repo(valid_permission(), {"cyber-security": rules})
                )
                self.assert_gate_fails(proc, "cyber-security.md", key, "retired")

    def test_fixture_security_or_fourth_server_fails(self) -> None:
        for extra in ("GITHUB_SECURITY", "GITHUB_FOURTH"):
            with self.subTest(extra=extra):
                fixture = valid_github_servers_fixture()
                servers = fixture["servers"]
                assert isinstance(servers, dict)
                servers[extra] = {
                    "command": [
                        "{env:HOME}/.local/bin/github-mcp-server",
                        "stdio",
                    ],
                    "environment": {},
                }
                proc = run_checker(
                    build_repo(valid_permission(), {}, servers_fixture=fixture)
                )
                self.assert_gate_fails(proc, "github-mcp-servers.json", extra)

    def test_fourth_github_mcp_server_fails(self) -> None:
        mcp = valid_mcp()
        mcp["GITHUB_FOURTH"] = {
            "type": "local",
            "command": ["{env:HOME}/.local/bin/github-mcp-server", "stdio"],
            "environment": {},
            "enabled": True,
        }
        proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
        self.assert_gate_fails(proc, "GITHUB_FOURTH")

    def test_github_wildcard_allow_reintroduced_fails(self) -> None:
        for agent in AGENT_NAMES:
            with self.subTest(agent=agent):
                rules = valid_agent_rules(agent)
                rules["GITHUB_*"] = "allow"
                proc = run_checker(
                    build_repo(valid_permission(), {agent: rules})
                )
                self.assert_gate_fails(proc, f"{agent}.md", "GITHUB_*", "deny")

    def test_missing_github_wildcard_deny_fails(self) -> None:
        rules = valid_agent_rules("coach")
        del rules["GITHUB_*"]
        proc = run_checker(build_repo(valid_permission(), {"coach": rules}))
        self.assert_gate_fails(proc, "coach.md", "GITHUB_*")

    def test_github_tool_level_allow_fails_resolution(self) -> None:
        rules = valid_agent_rules("developer")
        rules["GITHUB_issue_read"] = "allow"
        proc = run_checker(
            build_repo(valid_permission(), {"developer": rules})
        )
        self.assert_gate_fails(proc, "developer.md", "GITHUB_issue_read", "deny")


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
    """#526/#528/#592: reviewer toolset + 16-name write-surface reduction are pinned.

    The v2.4.2-measured four-toolset surface advertises 45 tools: 27 read,
    2 formal review-write, and 16 non-review write tools. The reviewer allows
    only the two formal review-write tools; the 15 are denied at the OpenCode
    permission layer after the namespace allow (last-match-wins) AND excluded
    at the MCP process layer by exactly one set-equal --exclude-tools argument.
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

    def test_lockdown_mode_flag_fails(self) -> None:
        command = list(REVIEWER_COMMAND) + ["--lockdown-mode"]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "--lockdown-mode",
        )

    # --- AC2: exactly one set-equal 15-tool --exclude-tools ---------------

    def test_missing_exclude_argument_fails(self) -> None:
        command = [
            arg for arg in REVIEWER_COMMAND if not arg.startswith("--exclude-tools")
        ]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--exclude-tools"
        )

    def test_two_exclude_arguments_fail(self) -> None:
        command = list(REVIEWER_COMMAND) + [REVIEWER_EXCLUDE_ARG]
        self.assert_gate_fails(
            self.run_with_command(command), "GITHUB_CODE_REVIEWER", "--exclude-tools"
        )

    def test_exclude_missing_entry_fails(self) -> None:
        entries = REVIEWER_DENY_TOOLS[:-1]
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(entries),
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "--exclude-tools",
        )

    def test_exclude_extra_entry_fails(self) -> None:
        entries = (*REVIEWER_DENY_TOOLS, "create_artifact")
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(entries),
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "--exclude-tools",
        )

    def test_exclude_duplicate_entry_fails(self) -> None:
        entries = (*REVIEWER_DENY_TOOLS[:-1], REVIEWER_DENY_TOOLS[0])
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(entries),
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "--exclude-tools",
        )

    def test_exclude_typo_fails_by_effect(self) -> None:
        """A typo'd exclude is silently ignored upstream and leaves a write."""
        typo = "merge_pull_requests"
        entries = tuple(
            typo if tool == "merge_pull_request" else tool
            for tool in REVIEWER_DENY_TOOLS
        )
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(entries),
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "merge_pull_request",
            "effective",
        )

    def test_reordered_exclude_csv_passes(self) -> None:
        """Set equality, not string equality (anti-brittleness guard)."""
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(reversed(REVIEWER_DENY_TOOLS)),
            )
            for arg in REVIEWER_COMMAND
        ]
        proc = self.run_with_command(command)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_review_write_tool_excluded_fails(self) -> None:
        entries = (
            "pull_request_review_write",
            *REVIEWER_DENY_TOOLS[1:],
        )
        command = [
            arg.replace(
                REVIEWER_EXCLUDE_ARG,
                "--exclude-tools=" + ",".join(entries),
            )
            for arg in REVIEWER_COMMAND
        ]
        self.assert_gate_fails(
            self.run_with_command(command),
            "GITHUB_CODE_REVIEWER",
            "pull_request_review_write",
            "review",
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


class ReviewerInventoryFixtureTests(GateTestCase):
    """#528 AC3/C1-C2: the versioned fixture is bound to pin/config/gate."""

    def run_with_fixture(
        self,
        fixture: dict[str, object] | None = None,
        fixture_text: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return run_checker(
            build_repo(
                valid_permission(),
                {},
                reviewer_fixture=fixture,
                reviewer_fixture_text=fixture_text,
            )
        )

    def test_mcp_version_is_inventory_baseline_not_an_install_pin(self) -> None:
        """#592: the recorded mcp_version is the measured baseline, not a pin."""
        fixture = valid_reviewer_fixture()
        fixture["mcp_version"] = "9.9.9"
        proc = self.run_with_fixture(fixture)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0 (no install.sh binding), got "
            f"{proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_invalid_mcp_version_fails(self) -> None:
        fixture = valid_reviewer_fixture()
        fixture["mcp_version"] = "latest"
        self.assert_gate_fails(self.run_with_fixture(fixture), "mcp_version")

    def test_commands_fixture_mismatch_fails(self) -> None:
        for label in ("missing-server", "extra-server", "duplicate", "stale"):
            with self.subTest(mutation=label):
                fixture = valid_reviewer_fixture()
                commands = fixture["commands"]
                assert isinstance(commands, dict)
                if label == "missing-server":
                    del commands["GITHUB_OAUTH"]
                elif label == "extra-server":
                    commands["GITHUB_FOURTH"] = list(DEFAULT_TOOLS)
                elif label == "duplicate":
                    commands["GITHUB"] = [*DEFAULT_TOOLS, DEFAULT_TOOLS[0]]
                else:
                    commands["GITHUB_CODE_REVIEWER"] = [
                        *REVIEWER_COMMAND_TOOLS,
                        "get_me",
                    ]
                self.assert_gate_fails(
                    self.run_with_fixture(fixture), "commands"
                )

    def test_fixture_toolset_mismatch_fails(self) -> None:
        fixture = valid_reviewer_fixture()
        fixture["toolsets"] = ["context", "repos", "pull_requests"]
        self.assert_gate_fails(self.run_with_fixture(fixture), "toolsets")

    def test_fixture_exclude_mismatch_fails(self) -> None:
        fixture = valid_reviewer_fixture()
        fixture["exclude_tools"] = list(REVIEWER_DENY_TOOLS[:-1])
        self.assert_gate_fails(
            self.run_with_fixture(fixture), "exclude_tools"
        )

    def test_simulated_new_upstream_write_missing_from_deny_fails(self) -> None:
        fixture = valid_reviewer_fixture()
        fixture["tools"] = [*REVIEWER_TOOLS, "create_artifact"]
        fixture["non_review_write_set"] = [
            *REVIEWER_DENY_TOOLS,
            "create_artifact",
        ]
        self.assert_gate_fails(
            self.run_with_fixture(fixture),
            "create_artifact",
            "non_review_write_set",
        )

    def test_recognized_deny_extras_do_not_weaken_coverage(self) -> None:
        """deny_set superset of fixture.non_review_write_set is allowed."""
        fixture = valid_reviewer_fixture()
        fixture["non_review_write_set"] = list(REVIEWER_DENY_TOOLS[:-1])
        proc = self.run_with_fixture(fixture)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_reordered_fixture_toolsets_pass(self) -> None:
        fixture = valid_reviewer_fixture()
        fixture["toolsets"] = list(reversed(REVIEWER_TOOLSETS))
        proc = self.run_with_fixture(fixture)
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_invalid_or_missing_fixture_fails_closed(self) -> None:
        proc = self.run_with_fixture(fixture_text="{ not json }")
        self.assert_gate_fails(proc, "reviewer-tool-inventory.json")
        root = build_repo(valid_permission(), {})
        (root / REVIEWER_INVENTORY_REL).unlink()
        proc = run_checker(root)
        self.assert_gate_fails(proc, "reviewer-tool-inventory.json")


class GitHubOAuthServerPinTests(GateTestCase):
    """#573 (MADR-0035): GITHUB_OAUTH argv, environment, order and fixture pins.

    AC1/AC2/AC4 and @cyber-security C1/C2/C6: exact argv (no other flag),
    exact one-key empty-override environment, agent rule order after
    GITHUB_*, and a command+environment fixture pinning the three remaining
    GitHub servers (#581/MADR-0037: GITHUB disabled rollback entry,
    GITHUB_CODE_REVIEWER and GITHUB_OAUTH).
    """

    def run_with_oauth(self, server: object) -> subprocess.CompletedProcess[str]:
        mcp = valid_mcp()
        if server is None:
            del mcp["GITHUB_OAUTH"]
        else:
            mcp["GITHUB_OAUTH"] = server
        return run_checker(build_repo(valid_permission(), {}, mcp=mcp))

    def oauth_with(
        self,
        command: list[str],
        environment: object = None,
        enabled: bool = True,
        server_type: str = "local",
    ) -> dict[str, object]:
        server: dict[str, object] = {
            "type": server_type,
            "command": command,
            "enabled": enabled,
        }
        if environment is not None:
            server["environment"] = environment
        else:
            server["environment"] = dict(GITHUB_OAUTH_ENVIRONMENT)
        return server

    def test_valid_github_oauth_config_passes(self) -> None:
        proc = run_checker(build_repo(valid_permission(), {}))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )

    def test_missing_or_disabled_or_non_local_server_fails(self) -> None:
        for mutation in ("removed", "disabled", "non-local"):
            with self.subTest(mutation=mutation):
                mcp = valid_mcp()
                if mutation == "removed":
                    del mcp["GITHUB_OAUTH"]
                else:
                    server = mcp["GITHUB_OAUTH"]
                    assert isinstance(server, dict)
                    if mutation == "disabled":
                        server["enabled"] = False
                    else:
                        server["type"] = "remote"
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, "GITHUB_OAUTH")

    def test_exact_argv_and_scope_set_pinned(self) -> None:
        for label, command in (
            (
                "missing-scopes",
                [
                    "{env:HOME}/.local/bin/github-mcp-server",
                    "stdio",
                ],
            ),
            (
                "wrong-scopes",
                [
                    "{env:HOME}/.local/bin/github-mcp-server",
                    "stdio",
                    "--oauth-scopes=repo",
                ],
            ),
            (
                "extra-scope",
                [
                    "{env:HOME}/.local/bin/github-mcp-server",
                    "stdio",
                    "--oauth-scopes=repo,read:org,admin:org",
                ],
            ),
            (
                "separate-scopes-arg",
                [
                    "{env:HOME}/.local/bin/github-mcp-server",
                    "stdio",
                    "--oauth-scopes",
                    "repo,read:org",
                ],
            ),
            (
                "wrong-transport",
                [
                    "{env:HOME}/.local/bin/github-mcp-server",
                    "http",
                    "--oauth-scopes=repo,read:org",
                ],
            ),
            (
                "wrong-binary",
                [
                    "{env:HOME}/.local/bin/other-mcp-server",
                    "stdio",
                    "--oauth-scopes=repo,read:org",
                ],
            ),
        ):
            with self.subTest(mutation=label):
                proc = self.run_with_oauth(self.oauth_with(list(command)))
                self.assert_gate_fails(proc, "GITHUB_OAUTH")

    def test_each_forbidden_flag_fails(self) -> None:
        for flag in GITHUB_OAUTH_FORBIDDEN_FLAGS:
            with self.subTest(flag=flag):
                command = list(GITHUB_OAUTH_COMMAND) + [f"{flag}=x"]
                proc = self.run_with_oauth(self.oauth_with(command))
                self.assert_gate_fails(proc, "GITHUB_OAUTH", flag)

    def test_environment_negative_fixtures_fail(self) -> None:
        for label, environment in (
            ("omitted-key", {}),
            ("non-empty-value", {"GITHUB_PERSONAL_ACCESS_TOKEN": "secret"}),
            (
                "extra-key",
                {
                    "GITHUB_PERSONAL_ACCESS_TOKEN": "",
                    "GITHUB_TOKEN_CODE_REVIEWER": "{env:GITHUB_TOKEN_CODE_REVIEWER}",
                },
            ),
            ("missing-environment", None),
            (
                "non-string-value",
                {"GITHUB_PERSONAL_ACCESS_TOKEN": 0},
            ),
        ):
            with self.subTest(mutation=label):
                server = self.oauth_with(list(GITHUB_OAUTH_COMMAND))
                if environment is None:
                    del server["environment"]
                else:
                    server["environment"] = environment
                proc = self.run_with_oauth(server)
                self.assert_gate_fails(proc, "GITHUB_OAUTH", "environment")

    def test_governed_rules_after_github_wildcard_in_every_agent(self) -> None:
        for agent in AGENT_NAMES:
            for key in (
                "GITHUB_OAUTH_*",
                "GITHUB_CODE_REVIEWER_*",
            ):
                with self.subTest(agent=agent, key=key):
                    rules = valid_agent_rules(agent)
                    value = rules.pop(key)
                    reordered: dict[str, str] = {key: value}
                    reordered.update(rules)
                    proc = run_checker(
                        build_repo(valid_permission(), {agent: reordered})
                    )
                    self.assert_gate_fails(proc, f"{agent}.md", key, "after")

    def test_missing_explicit_deny_in_deny_agents_fails(self) -> None:
        for agent in ("coach", "code-reviewer"):
            with self.subTest(agent=agent):
                rules = valid_agent_rules(agent)
                del rules["GITHUB_OAUTH_*"]
                proc = run_checker(
                    build_repo(valid_permission(), {agent: rules})
                )
                self.assert_gate_fails(proc, f"{agent}.md", "GITHUB_OAUTH_*")

    def test_root_wildcard_cannot_rewiden_oauth_namespace(self) -> None:
        permission = valid_permission()
        permission["GITHUB_*"] = "allow"
        proc = run_checker(build_repo(permission, {}))
        self.assert_gate_fails(proc, "GITHUB_*")

    # --- AC1/AC2: command + environment fixture for the three servers ------

    def test_existing_server_command_or_environment_mutation_fails_fixture(
        self,
    ) -> None:
        mutations = (
            "GITHUB",
            "GITHUB_CODE_REVIEWER",
        )
        for name in mutations:
            with self.subTest(server=name, field="command"):
                mcp = valid_mcp()
                server = mcp[name]
                assert isinstance(server, dict)
                command = list(server["command"])  # type: ignore[arg-type]
                command = [*command, "--lockdown-mode"]
                server["command"] = command
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, name, "command")
            with self.subTest(server=name, field="environment"):
                mcp = valid_mcp()
                server = mcp[name]
                assert isinstance(server, dict)
                environment = dict(server["environment"])  # type: ignore[arg-type]
                environment["EXTRA_TOKEN"] = "x"
                server["environment"] = environment
                proc = run_checker(build_repo(valid_permission(), {}, mcp=mcp))
                self.assert_gate_fails(proc, name, "environment")

    def test_fixture_missing_invalid_or_mismatched_fails_closed(self) -> None:
        root = build_repo(valid_permission(), {})
        (root / GITHUB_SERVERS_FIXTURE_REL).unlink()
        self.assert_gate_fails(run_checker(root), "github-mcp-servers.json")
        proc = run_checker(
            build_repo(valid_permission(), {}, servers_fixture_text="{ not json }")
        )
        self.assert_gate_fails(proc, "github-mcp-servers.json")
        fixture = valid_github_servers_fixture()
        servers = fixture["servers"]
        assert isinstance(servers, dict)
        servers.pop("GITHUB_OAUTH")
        proc = run_checker(
            build_repo(valid_permission(), {}, servers_fixture=fixture)
        )
        self.assert_gate_fails(proc, "github-mcp-servers.json", "GITHUB_OAUTH")
        fixture = valid_github_servers_fixture()
        servers = fixture["servers"]
        assert isinstance(servers, dict)
        oauth = servers["GITHUB_OAUTH"]
        assert isinstance(oauth, dict)
        oauth["environment"] = {"GITHUB_PERSONAL_ACCESS_TOKEN": ""}
        oauth["command"] = list(GITHUB_OAUTH_COMMAND) + ["--read-only"]
        proc = run_checker(
            build_repo(valid_permission(), {}, servers_fixture=fixture)
        )
        self.assert_gate_fails(proc, "GITHUB_OAUTH", "command")


class GitHubOAuthToolDenyTests(GateTestCase):
    """#576 (MADR-0036): ordered per-agent GITHUB_OAUTH tool denies + resolution.

    The approved deny table (4 / 13 / 16) is one gate-9 SSOT bound by name to
    the v2.4.2-measured inventory and classification table; every deny must be written after the
    GITHUB_OAUTH_* allow (last-match-wins), and the gate resolves
    representative tool IDs of the remaining GitHub namespaces per agent.
    """

    def rules_with_inserted_denies(
        self, agent: str, denies: tuple[str, ...]
    ) -> dict[str, str]:
        rules = valid_agent_rules(agent)
        for key in GITHUB_OAUTH_DENY_KEYS.get(agent, ()):
            rules.pop(key, None)
        rebuilt: dict[str, str] = {}
        for key, value in rules.items():
            rebuilt[key] = value
            if key == "GITHUB_OAUTH_*":
                for deny in denies:
                    rebuilt[deny] = "deny"
        return rebuilt

    def test_deny_table_shape_is_4_13_16(self) -> None:
        self.assertEqual(len(GITHUB_OAUTH_DENY_TOOLS["architect"]), 4)
        self.assertEqual(len(GITHUB_OAUTH_DENY_TOOLS["developer"]), 4)
        self.assertEqual(len(GITHUB_OAUTH_DENY_TOOLS["devops"]), 4)
        self.assertEqual(len(GITHUB_OAUTH_DENY_TOOLS["scrum-master"]), 13)
        self.assertEqual(len(GITHUB_OAUTH_DENY_TOOLS["cyber-security"]), 16)
        self.assertEqual(
            GITHUB_OAUTH_DENY_TOOLS["cyber-security"],
            GITHUB_OAUTH_DENY_TOOLS["scrum-master"]
            + ("issue_write", "sub_issue_write", "update_issue_status"),
        )

    def test_madr_0039_formal_review_deny_omission_fails(self) -> None:
        """#646 (MADR-0039): omitting either formal-review deny on any OAuth agent fails Gate 9."""
        formal_review_tools = (
            "add_comment_to_pending_review",
            "pull_request_review_write",
        )
        for agent, keys in GITHUB_OAUTH_DENY_KEYS.items():
            for tool in formal_review_tools:
                key = f"GITHUB_OAUTH_{tool}"
                with self.subTest(agent=agent, omitted=key):
                    denies = tuple(k for k in keys if k != key)
                    proc = run_checker(
                        build_repo(
                            valid_permission(),
                            {agent: self.rules_with_inserted_denies(agent, denies)},
                        )
                    )
                    self.assert_gate_fails(
                        proc,
                        f"{agent}.md",
                        f"missing required tool-level deny '{key}'",
                    )

    def test_each_missing_deny_fails(self) -> None:
        for agent, keys in GITHUB_OAUTH_DENY_KEYS.items():
            for key in keys:
                with self.subTest(agent=agent, key=key):
                    denies = tuple(k for k in keys if k != key)
                    proc = run_checker(
                        build_repo(
                            valid_permission(),
                            {agent: self.rules_with_inserted_denies(agent, denies)},
                        )
                    )
                    self.assert_gate_fails(proc, f"{agent}.md", key)

    def test_wrong_deny_value_fails(self) -> None:
        for agent, keys in GITHUB_OAUTH_DENY_KEYS.items():
            for key in keys:
                with self.subTest(agent=agent, key=key):
                    rules = self.rules_with_inserted_denies(agent, keys)
                    rules[key] = "allow"
                    proc = run_checker(
                        build_repo(valid_permission(), {agent: rules})
                    )
                    self.assert_gate_fails(proc, f"{agent}.md", key)

    def test_reordered_denies_fail(self) -> None:
        for agent, keys in GITHUB_OAUTH_DENY_KEYS.items():
            with self.subTest(agent=agent):
                swapped = (keys[1], keys[0], *keys[2:])
                proc = run_checker(
                    build_repo(
                        valid_permission(),
                        {agent: self.rules_with_inserted_denies(agent, swapped)},
                    )
                )
                self.assert_gate_fails(proc, f"{agent}.md", "order")

    def test_deny_before_namespace_allow_fails(self) -> None:
        for agent, keys in GITHUB_OAUTH_DENY_KEYS.items():
            with self.subTest(agent=agent):
                rules = valid_agent_rules(agent)
                for key in keys:
                    rules.pop(key)
                reordered: dict[str, str] = {}
                for key, value in rules.items():
                    if key == "GITHUB_OAUTH_*":
                        for deny in keys:
                            reordered[deny] = "deny"
                    reordered[key] = value
                proc = run_checker(
                    build_repo(valid_permission(), {agent: reordered})
                )
                self.assert_gate_fails(proc, f"{agent}.md", keys[0], "after")

    def test_deny_on_wrong_agent_fails(self) -> None:
        cases = (
            ("architect", "GITHUB_OAUTH_merge_pull_request"),
            ("coach", "GITHUB_OAUTH_create_repository"),
            ("developer", "GITHUB_OAUTH_issue_write"),
        )
        for agent, key in cases:
            with self.subTest(agent=agent, key=key):
                rules = valid_agent_rules(agent)
                rules[key] = "deny"
                proc = run_checker(build_repo(valid_permission(), {agent: rules}))
                self.assert_gate_fails(proc, f"{agent}.md", key)

    def test_unknown_oauth_tool_key_fails(self) -> None:
        rules = valid_agent_rules("architect")
        rules["GITHUB_OAUTH_issue_close"] = "deny"
        proc = run_checker(build_repo(valid_permission(), {"architect": rules}))
        self.assert_gate_fails(proc, "architect.md", "issue_close")

    def test_typo_in_deny_tool_name_fails(self) -> None:
        rules = valid_agent_rules("scrum-master")
        typo = "GITHUB_OAUTH_merge_pull_requests"
        rules[typo] = rules.pop("GITHUB_OAUTH_merge_pull_request")
        proc = run_checker(build_repo(valid_permission(), {"scrum-master": rules}))
        self.assert_gate_fails(
            proc, "scrum-master.md", "GITHUB_OAUTH_merge_pull_request", typo
        )

    def test_deny_names_bound_to_pinned_inventory(self) -> None:
        fixture = valid_reviewer_fixture()
        for field in ("tools", "non_review_write_set", "exclude_tools"):
            values = fixture[field]
            assert isinstance(values, list)
            fixture[field] = [v for v in values if v != "fork_repository"]
        proc = run_checker(
            build_repo(valid_permission(), {}, reviewer_fixture=fixture)
        )
        self.assert_gate_fails(
            proc, "GITHUB_OAUTH", "fork_repository", "inventory"
        )


class ToolClassificationTests(GateTestCase):
    """#592 (MADR-0038): one classification table over the inventory, fail-closed.

    Unknown tools count as denied; the table must agree in both directions with
    the per-agent GITHUB_OAUTH deny lists, the reviewer exclude/deny set and the
    committed inventory. A tool without a row fails the gate.
    """

    def run_with_classification(
        self,
        table: dict[str, object] | None = None,
        table_text: str | None = None,
        **kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        return run_checker(
            build_repo(
                valid_permission(),
                {},
                classification=table,
                classification_text=table_text,
                **kwargs,  # type: ignore[arg-type]
            )
        )

    def test_missing_row_for_inventory_tool_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        del rows["get_me"]
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "get_me", "without a classification row")

    def test_extra_row_for_unknown_tool_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        rows["ghost_tool"] = {
            "allowed_agents": list(FIVE_OAUTH_AGENTS),
            "reviewer": "unavailable",
        }
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "ghost_tool", "absent from the inventory")

    def test_table_denies_tool_agent_list_allows_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["get_me"]
        assert isinstance(row, dict)
        row["allowed_agents"] = [
            agent
            for agent in FIVE_OAUTH_AGENTS
            if agent != "architect"
        ]
        proc = self.run_with_classification(table)
        self.assert_gate_fails(
            proc, "classification table denies get_me", "architect.md"
        )

    def test_table_allows_tool_agent_deny_list_denies_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["create_repository"]
        assert isinstance(row, dict)
        row["allowed_agents"] = [
            *row["allowed_agents"],  # type: ignore[list-item]
            "architect",
        ]
        proc = self.run_with_classification(table)
        self.assert_gate_fails(
            proc, "architect.md", "create_repository", "classification table"
        )

    def test_reviewer_deny_mismatch_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["get_me"]
        assert isinstance(row, dict)
        row["reviewer"] = "deny"
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "reviewer exclude/deny", "get_me")

    def test_reviewer_allow_mismatch_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["issue_write"]
        assert isinstance(row, dict)
        row["reviewer"] = "allow"
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "issue_write", "reviewer command excludes")

    def test_unavailable_tool_with_disposition_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["search_users"]
        assert isinstance(row, dict)
        row["reviewer"] = "allow"
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "search_users", "unavailable")

    def test_reviewer_tool_marked_unavailable_fails(self) -> None:
        table = valid_classification()
        rows = table["tools"]
        assert isinstance(rows, dict)
        row = rows["get_me"]
        assert isinstance(row, dict)
        row["reviewer"] = "unavailable"
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "get_me", "unavailable")

    def test_unknown_disposition_must_be_deny(self) -> None:
        table = valid_classification()
        table["unknown_disposition"] = "allow"
        proc = self.run_with_classification(table)
        self.assert_gate_fails(proc, "unknown_disposition", "deny")

    def test_missing_or_invalid_classification_fails_closed(self) -> None:
        proc = self.run_with_classification(table_text="{ not json }")
        self.assert_gate_fails(proc, "github-mcp-tool-classification.json")
        root = build_repo(valid_permission(), {})
        (root / CLASSIFICATION_REL).unlink()
        proc = run_checker(root)
        self.assert_gate_fails(proc, "github-mcp-tool-classification.json")

    def test_real_repo_classification_passes_without_install_pin(self) -> None:
        proc = run_checker(REPO_ROOT)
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
            "get_orientation",
            "Warm-up",
            "Work Intervals",
            "Recovery / Rest Periods",
            "Wind-down / Cool-down",
            "INTERVALS",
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
        self.assertNotIn("kis-yagni", body)
        self.assertRegex(
            body,
            r"KIS & YAGNI[^\n]*`home-governance`[^\n]*§9",
            "coach body must retain the inline KIS & YAGNI invariant referencing home-governance §9",
        )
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
