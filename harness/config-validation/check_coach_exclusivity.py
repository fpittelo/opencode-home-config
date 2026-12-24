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

Governed namespaces (#150 for INTERVALS_*, renamed from COACH_MAIN by #586;
#207/MADR-0009 for BROWSER_*, #252 /
MADR-0011 for the extended GitHub MCP namespaces, #311/MADR-0014 for the
Projects v2 planning namespace, #365/MADR-0008 for the OpenRouter MCP and
code-reviewer GitHub namespaces — audit finding D2; #576/MADR-0036 five-agent
GITHUB_OAUTH access):

  ==================  ==========================  ============================
  Namespace           Canonical patterns          Sole allow whitelist
  ==================  ==========================  ============================
  INTERVALS_*         INTERVALS_*                 coach.md
  BROWSER_*           BROWSER_*                   developer.md, devops.md
  OPENROUTER_*        OPENROUTER_*                architect.md, coach.md
  GITHUB_CODE_REVIEWER_*  GITHUB_CODE_REVIEWER_*  code-reviewer.md
  GITHUB_OAUTH_*      GITHUB_OAUTH_*              architect.md, cyber-security.md,
                                                  developer.md, devops.md,
                                                  scrum-master.md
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
servers were renamed to space-free names by #108). The COACH_* namespace
(COACH_MAIN_* and the COACH_DEV_*/COACH_QA_* toggle keys retired with their
servers, #500, see `arc42/03` §3) was renamed to INTERVALS_* by #586: any
permission key or mcp server name starting with COACH fails the gate, so the
old and the new name cannot coexist.

The gate also pins the Coach MCP topology itself (`mcp` block of
opencode.jsonc, #500/#586, #635/MADR-0043): exactly one server, named
INTERVALS, enabled, and using the official legacy top-level remote entry
(`type: remote`, `url: https://mcp.intervals.icu/mcp`, no
command/environment/oauth/headers, no API-key variable text), with no server
name starting with COACH remaining. The 44-tool live snapshot (2026-12-23) is
classified in `intervals-mcp-tool-classification.json`; @coach carries an
explicit 19-read + 9-workflow-write allow-list and 16 ordered denies (no
wildcard allow; unknown = deny via the root baseline), the six other agents
keep `INTERVALS_*: deny`, and the root denies the two MCP resources (0
INTERVALS:* skills advertised → no skill rule).

#581 (MADR-0037): the token-based `GITHUB` server is disabled but kept as the
rollback entry — its entry must exist with `enabled` exactly `false` (a
removed entry, `enabled: true` or a missing `enabled` key each fail), while
its command and environment stay pinned by the fixture. The security-alert
namespace is retired: no `GITHUB_SECURITY` server entry, no `GITHUB_SECURITY_*`
root permission key and no `GITHUB_SECURITY*` agent front-matter key may exist
(absence asserted by prefix). No agent file may carry a `GITHUB_*: allow` rule
and representative `GITHUB_<tool>` tool IDs must resolve to `deny` for every
agent. The gate and the fixture hold exactly three remaining GitHub servers
(`GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`); a fourth entry fails the
gate.

The OpenRouter MCP server key is pinned to `OPENROUTER` (#510): the key is
the `/mcps` display name and the tool namespace, and permission globs are
case-sensitive on Linux — a silent lowercase revert would re-open the
billing/spend namespace to five agents.

The GITHUB_OAUTH OAuth evaluation server (#573, MADR-0035) is pinned from the
same parsed `mcp` object plus the `github-mcp-servers.json` fixture:
 - the `GITHUB_OAUTH` entry is local, enabled, and carries exactly the pinned
   binary path + `stdio` + one `--oauth-scopes=repo,read:org` argument (any
   other flag fails, including `--oauth-client-id`, `--oauth-client-secret`,
   `--oauth-callback-port`, `--read-only`, `--toolsets`, `--features`,
   `--log-file`, `--enable-command-logging`);
 - its `environment` block holds exactly one key,
   `GITHUB_PERSONAL_ACCESS_TOKEN`, with the empty value `""` (the defensive
   override that keeps the inherited PAT from taking over; removing it makes
   the server fall back silently to the static token, so this gate is the
   fail-closed control);
 - the command and environment of the three remaining GitHub servers
   (`GITHUB`, `GITHUB_CODE_REVIEWER`, `GITHUB_OAUTH`) equal the committed
   fixture;
 - in every agent file that carries both rules, the two governed GitHub
   namespace rules (`GITHUB_OAUTH_*`, `GITHUB_CODE_REVIEWER_*`) follow
   `GITHUB_*` (last-match-wins order), and no root `GITHUB_*` wildcard can
   re-widen the namespace;
 - since #576 (MADR-0036) the ordered per-agent `GITHUB_OAUTH_<tool>`
   denies come from ONE shared table (`GITHUB_OAUTH_DENY_TOOLS`, 4 / 13 /
   16 tools), are required verbatim after `GITHUB_OAUTH_*: allow`, are
   bound by name to the committed v2.4.2-measured tool inventory fixture, and
   representative tool IDs of the remaining GitHub namespaces resolve per
   agent by last-match-wins over the ordered rules. #646 (MADR-0039, #609)
   denies `add_comment_to_pending_review` and `pull_request_review_write` for
   all five OAuth agents, preserving formal GitHub reviews exclusively with
   the independent `@devfpittelo` identity via `GITHUB_CODE_REVIEWER`.

Usage: check_coach_exclusivity.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from jsonc_utils import strip_jsonc

FRONT_MATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


class _DuplicateKeyError(ValueError):
    """Raised when a JSON fixture repeats a key (last value would win silently)."""


def no_duplicate_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise _DuplicateKeyError(f"duplicate fixture key '{key}'")
        result[key] = value
    return result

# Governed namespaces: canonical permission patterns plus the only agent
# specs allowed to carry "allow" (#150 for COACH_*, #207/MADR-0009 for the
# Playwright browser MCP namespace, #252/MADR-0011 for the extended GitHub
# MCP namespaces, #311/MADR-0014 for the Projects v2 planning namespace,
# #365/MADR-0008 for the OpenRouter MCP and code-reviewer GitHub
# namespaces — audit finding D2).
NAMESPACE_POLICIES = {
    # #586: renamed from COACH_MAIN/COACH_* to INTERVALS/INTERVALS_*.
    "INTERVALS": {
        "keys": ("INTERVALS_*",),
        "allow_agents": frozenset({"coach.md"}),
        "provenance": "#150, renamed #586",
    },
    "BROWSER": {
        "keys": ("BROWSER_*",),
        "allow_agents": frozenset({"developer.md", "devops.md"}),
        "provenance": "#207 (MADR-0009)",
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
    # #573 (MADR-0035) / #576 (MADR-0036): the OAuth server is allowed to the
    # five GITHUB_* allow agents (architect, cyber-security, developer, devops,
    # scrum-master); coach and code-reviewer carry an explicit deny. The rule
    # follows GITHUB_* (last-match-wins) and the ordered tool denies follow it.
    "GITHUB_OAUTH": {
        "keys": ("GITHUB_OAUTH_*",),
        "allow_agents": frozenset(
            {
                "architect.md",
                "cyber-security.md",
                "developer.md",
                "devops.md",
                "scrum-master.md",
            }
        ),
        "provenance": "#573 (MADR-0035); #576 (MADR-0036)",
    },
}

# #576 (MADR-0036) / #646 (MADR-0039): the approved ordered GITHUB_OAUTH tool
# deny table — the single gate-9 SSOT for the per-agent OAuth tool denies
# (written after the GITHUB_OAUTH_* allow, last-match-wins). Bound by name to
# the committed v2.4.2-measured tool inventory fixture and the classification
# table; table shape 4 / 13 / 16. The two formal-review tools
# (add_comment_to_pending_review, pull_request_review_write) are denied for all
# five OAuth agents, preserving formal reviews exclusively with the
# independent @devfpittelo identity via GITHUB_CODE_REVIEWER.
GITHUB_OAUTH_SCOPED_DENY_TOOLS: tuple[str, ...] = (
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
)
GITHUB_OAUTH_DENY_TOOLS: dict[str, tuple[str, ...]] = {
    "architect.md": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "developer.md": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "devops.md": (
        "create_repository",
        "fork_repository",
        "add_comment_to_pending_review",
        "pull_request_review_write",
    ),
    "scrum-master.md": GITHUB_OAUTH_SCOPED_DENY_TOOLS,
    "cyber-security.md": (
        *GITHUB_OAUTH_SCOPED_DENY_TOOLS,
        "issue_write",
        "sub_issue_write",
        "update_issue_status",
    ),
}

GITHUB_OAUTH_BINARY = "{env:HOME}/.local/bin/github-mcp-server"
GITHUB_OAUTH_SCOPES = "repo,read:org"
GITHUB_OAUTH_COMMAND: tuple[str, ...] = (
    GITHUB_OAUTH_BINARY,
    "stdio",
    f"--oauth-scopes={GITHUB_OAUTH_SCOPES}",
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
GITHUB_SERVERS_FIXTURE = "github-mcp-servers.json"
GITHUB_SERVERS = (
    "GITHUB",
    "GITHUB_CODE_REVIEWER",
    "GITHUB_OAUTH",
)
# #581 (MADR-0037): retired namespace prefix — absence is asserted in the mcp
# block, the root permission object and every agent front-matter.
GITHUB_SECURITY_PREFIX = "GITHUB_SECURITY"
# #586: the Coach server/namespace was renamed COACH_MAIN -> INTERVALS; no
# server name or permission key starting with COACH may remain.
RETIRED_COACH_PREFIX = "COACH"

# Governed partial-allow postures (#252, MADR-0011 C3):
# namespace -> agent file -> tool-level permission keys required verbatim
# inside an otherwise denied namespace. Both partial-allow postures retired
# with their servers (MADR-0022): the GITHUB_ACTIONS @developer read-only
# triage (#401) moved to the pinned gh CLI under the bash tiers gate
# (check_bash_permission_tiers.py — root deny tail + the @devops write
# carve-out), and the GITHUB_PROJECTS governed writes (#400) retired because
# the Projects v2 namespace is no longer served by any MCP server.
PARTIAL_ALLOW_POLICIES: dict[str, dict[str, dict[str, str]]] = {}

# Required tool-level DENY postures (#526/#528, MADR-0022 addenda 2026-12-13 /
# 2026-12-17): one ordered non-review write-surface tuple is the gate-9 SSOT
# driving the per-agent ordered permission denies AND the reviewer server's
# --exclude-tools CSV, both bound to the committed v2.4.2-measured
# tool-name-only inventory fixture and the classification table. Keys listed here are exempt from pattern drift for the
# designated agent only; anywhere else they are drift.
GITHUB_CODE_REVIEWER_REVIEW_WRITE_TOOLS = frozenset(
    {"pull_request_review_write", "add_comment_to_pending_review"}
)
GITHUB_CODE_REVIEWER_DENY_TOOLS: tuple[str, ...] = (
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
GITHUB_CODE_REVIEWER_DENY_SET = frozenset(GITHUB_CODE_REVIEWER_DENY_TOOLS)
GITHUB_CODE_REVIEWER_REVIEW_INVENTORY = "reviewer-tool-inventory.json"
GITHUB_TOOL_CLASSIFICATION = "github-mcp-tool-classification.json"
REQUIRED_DENY_POLICIES: dict[str, dict[str, tuple[str, ...]]] = {
    "GITHUB_CODE_REVIEWER": {
        "code-reviewer.md": tuple(
            f"GITHUB_CODE_REVIEWER_{tool}"
            for tool in GITHUB_CODE_REVIEWER_DENY_TOOLS
        ),
    },
    # #576 (MADR-0036): the approved ordered GITHUB_OAUTH tool denies, one
    # shared table driving the per-agent required-deny posture and the
    # pattern-drift exemption (only the designated agent's keys are exempt).
    "GITHUB_OAUTH": {
        agent: tuple(f"GITHUB_OAUTH_{tool}" for tool in tools)
        for agent, tools in GITHUB_OAUTH_DENY_TOOLS.items()
    },
}

# #635 (MADR-0043): official Intervals.icu MCP Connector — remote Streamable
# HTTP with CIMD OAuth, no API key. The 44-tool live snapshot (2026-12-23) is
# classified in a committed fixture; @coach gets an explicit allow-list (no
# wildcard allow), 16 tools are denied explicitly after the allows, and the
# root INTERVALS_*: deny baseline keeps unknown tools denied.
INTERVALS_SERVER_URL = "https://mcp.intervals.icu/mcp"
INTERVALS_CLASSIFICATION = "intervals-mcp-tool-classification.json"
INTERVALS_SNAPSHOT_DATE = "2026-12-23"
INTERVALS_SNAPSHOT_TOOL_COUNT = 44
INTERVALS_CLASSES = ("read", "write", "delete", "admin")
INTERVALS_READ_TOOLS: tuple[str, ...] = (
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
INTERVALS_WRITE_TOOLS: tuple[str, ...] = (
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
INTERVALS_DELETE_TOOLS: tuple[str, ...] = (
    "delete_activity",
    "delete_duplicate_activities",
    "delete_planned_event",
    "delete_library_item",
)
INTERVALS_ADMIN_TOOLS: tuple[str, ...] = (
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
INTERVALS_ALLOW_SET = frozenset(INTERVALS_ALLOW_TOOLS)
INTERVALS_DENY_SET = frozenset(INTERVALS_DENY_TOOLS)
INTERVALS_ALL_TOOLS = INTERVALS_ALLOW_SET | INTERVALS_DENY_SET
INTERVALS_TOOL_CLASSES: dict[str, str] = {
    **{tool: "read" for tool in INTERVALS_READ_TOOLS},
    **{tool: "write" for tool in INTERVALS_WRITE_TOOLS},
    **{tool: "delete" for tool in INTERVALS_DELETE_TOOLS},
    **{tool: "admin" for tool in INTERVALS_ADMIN_TOOLS},
}
INTERVALS_ALLOW_KEYS = tuple(f"INTERVALS_{tool}" for tool in INTERVALS_ALLOW_TOOLS)
INTERVALS_DENY_KEYS = tuple(f"INTERVALS_{tool}" for tool in INTERVALS_DENY_TOOLS)
INTERVALS_TOOL_KEYS = frozenset(
    {f"INTERVALS_{tool}" for tool in INTERVALS_ALL_TOOLS}
)
INTERVALS_EXPECTED_KEYS = frozenset({"type", "url", "enabled"})
INTERVALS_UNKNOWN_PROBE = "INTERVALS_unknown_tool"
INTERVALS_COACH_STAR_PROBE = "INTERVALS_coach_list_athletes"

# #576 (MADR-0036): the two governed GitHub namespace wildcard rules that must
# follow `GITHUB_*` in every agent file that carries both (regardless of the
# GITHUB_* value — a misplaced line would reopen a governed namespace).
GITHUB_ORDER_GOVERNED_KEYS = (
    "GITHUB_OAUTH_*",
    "GITHUB_CODE_REVIEWER_*",
)

# #576 (MADR-0036): representative tool IDs resolved by last-match-wins over
# the remaining GitHub namespaces per agent. Per-agent GITHUB_OAUTH deny tools
# are added to these probes so every required tool deny is resolution-checked.
GITHUB_RESOLUTION_PROBES = (
    "GITHUB_issue_read",
    "GITHUB_issue_write",
    "GITHUB_OAUTH_issue_read",
    "GITHUB_OAUTH_issue_write",
    "GITHUB_OAUTH_merge_pull_request",
    "GITHUB_OAUTH_add_issue_comment",
    "GITHUB_OAUTH_add_comment_to_pending_review",
    "GITHUB_OAUTH_pull_request_review_write",
    "GITHUB_CODE_REVIEWER_issue_read",
    "GITHUB_CODE_REVIEWER_pull_request_review_write",
    "GITHUB_CODE_REVIEWER_add_comment_to_pending_review",
    "GITHUB_CODE_REVIEWER_issue_write",
)


def _fixture_string_list(
    data: dict[str, object], key: str, rel: Path, failures: list[str]
) -> list[str] | None:
    """Validate a non-empty duplicate-free tool-name list in the fixture."""
    value = data.get(key)
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
    ):
        failures.append(
            f"{rel}: fixture '{key}' must be a non-empty list of tool-name "
            f"strings (#528)"
        )
        return None
    if len(set(value)) != len(value):
        failures.append(
            f"{rel}: fixture '{key}' must not contain duplicate entries (#528)"
        )
        return None
    return value


def _load_inventory_commands(
    raw: dict[str, object], rel: Path, failures: list[str]
) -> dict[str, list[str]] | None:
    """Validate the per-command committed tool lists (#592)."""
    value = raw.get("commands")
    if not isinstance(value, dict):
        failures.append(
            f"{rel}: fixture 'commands' must be an object naming the three "
            f"GitHub server commands (#592 fail-closed inventory)"
        )
        return None
    if set(value) != set(GITHUB_SERVERS):
        failures.append(
            f"{rel}: fixture commands must name exactly {sorted(GITHUB_SERVERS)} "
            f"(#592); found {sorted(value)}"
        )
        return None
    parsed: dict[str, list[str]] = {}
    for server in GITHUB_SERVERS:
        entry = value.get(server)
        if (
            not isinstance(entry, list)
            or not entry
            or not all(isinstance(item, str) and item for item in entry)
        ):
            failures.append(
                f"{rel}: fixture commands.{server} must be a non-empty list of "
                f"tool-name strings (#592)"
            )
            return None
        if len(set(entry)) != len(entry):
            failures.append(
                f"{rel}: fixture commands.{server} must not contain duplicate "
                f"entries (#592)"
            )
            return None
        parsed[server] = list(entry)
    return parsed


def load_reviewer_inventory(
    root: Path, failures: list[str]
) -> dict[str, object] | None:
    """Load and bind the committed reviewer tool-name inventory fixture (#528)."""
    path = (
        root
        / "harness"
        / "config-validation"
        / GITHUB_CODE_REVIEWER_REVIEW_INVENTORY
    )
    rel = path.relative_to(root)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(
            f"{rel}: unreadable or invalid reviewer inventory fixture ({exc})"
        )
        return None
    if not isinstance(raw, dict):
        failures.append(
            f"{rel}: reviewer inventory fixture must be a JSON object (#528)"
        )
        return None
    version = raw.get("mcp_version")
    if not isinstance(version, str) or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        failures.append(
            f"{rel}: fixture 'mcp_version' must be an X.Y.Z string (#528)"
        )
        version = None
    toolsets = _fixture_string_list(raw, "toolsets", rel, failures)
    tools = _fixture_string_list(raw, "tools", rel, failures)
    review = _fixture_string_list(raw, "review_write_tools", rel, failures)
    non_review = _fixture_string_list(raw, "non_review_write_set", rel, failures)
    excludes = _fixture_string_list(raw, "exclude_tools", rel, failures)

    commands = _load_inventory_commands(raw, rel, failures)
    if toolsets is not None and (
        len(toolsets) != len(GITHUB_CODE_REVIEWER_TOOLSETS)
        or set(toolsets) != GITHUB_CODE_REVIEWER_TOOLSETS
    ):
        failures.append(
            f"{rel}: fixture toolsets must match the configured reviewer "
            f"toolset set {sorted(GITHUB_CODE_REVIEWER_TOOLSETS)} (#528); "
            f"found {sorted(toolsets)}"
        )
    if excludes is not None and sorted(excludes) != sorted(
        GITHUB_CODE_REVIEWER_DENY_TOOLS
    ):
        failures.append(
            f"{rel}: fixture exclude_tools must be set-equal to the gate-9 "
            f"deny set {sorted(GITHUB_CODE_REVIEWER_DENY_TOOLS)} (#528); "
            f"found {sorted(excludes)}"
        )
    if review is not None and set(review) != GITHUB_CODE_REVIEWER_REVIEW_WRITE_TOOLS:
        failures.append(
            f"{rel}: fixture review_write_tools must equal the review-write "
            f"allow set {sorted(GITHUB_CODE_REVIEWER_REVIEW_WRITE_TOOLS)} (#528); "
            f"found {sorted(review)}"
        )
    if non_review is not None:
        missing = sorted(set(non_review) - GITHUB_CODE_REVIEWER_DENY_SET)
        if missing:
            failures.append(
                f"{rel}: gate deny set does not cover fixture "
                f"non_review_write_set — missing {', '.join(missing)} "
                f"(#528 fail-closed coverage)"
            )
    if tools is not None:
        if excludes is not None:
            missing_excluded = sorted(set(excludes) - set(tools))
            if missing_excluded:
                failures.append(
                    f"{rel}: fixture exclude_tools names not in fixture tools "
                    f"{missing_excluded} would be silently ignored upstream (#528)"
                )
        if review is not None:
            missing_review = sorted(set(review) - set(tools))
            if missing_review:
                failures.append(
                    f"{rel}: fixture review_write_tools missing from fixture "
                    f"tools {missing_review} (#528)"
                )
        if non_review is not None:
            missing_writes = sorted(set(non_review) - set(tools))
            if missing_writes:
                failures.append(
                    f"{rel}: fixture non_review_write_set missing from fixture "
                    f"tools {missing_writes} (#528)"
                )
        if excludes is not None:
            effective = set(tools) - set(excludes)
            still_write = sorted(set(non_review or ()) & effective)
            if still_write:
                failures.append(
                    f"{rel}: fixture excludes leave non-review write tool(s) "
                    f"effective {still_write} — a typo'd/unknown exclude is "
                    f"silently ignored upstream (#528 fail-closed effect)"
                )
            if review is not None:
                lost_review = sorted(set(review) - effective)
                if lost_review:
                    failures.append(
                        f"{rel}: fixture excludes strip formal review-write "
                        f"tool(s) {lost_review} (#528)"
                    )
    if tools is not None and excludes is not None and commands is not None:
        expected_reviewer = set(tools) - set(excludes)
        if set(commands["GITHUB_CODE_REVIEWER"]) != expected_reviewer:
            missing = sorted(expected_reviewer - set(commands["GITHUB_CODE_REVIEWER"]))
            extra = sorted(set(commands["GITHUB_CODE_REVIEWER"]) - expected_reviewer)
            failures.append(
                f"{rel}: fixture commands.GITHUB_CODE_REVIEWER must equal "
                f"fixture tools minus fixture exclude_tools (#592); missing "
                f"{missing}, extra {extra}"
            )
    if (
        version is None
        or commands is None
        or toolsets is None
        or tools is None
        or review is None
        or non_review is None
        or excludes is None
    ):
        return None
    return raw


def load_tool_classification(
    root: Path, failures: list[str]
) -> dict[str, object] | None:
    """Load the committed per-tool classification table (#592 AC3)."""
    path = root / "harness" / "config-validation" / GITHUB_TOOL_CLASSIFICATION
    rel = path.relative_to(root)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(
            f"{rel}: unreadable or invalid tool classification table ({exc})"
        )
        return None
    if not isinstance(raw, dict):
        failures.append(f"{rel}: classification table must be a JSON object")
        return None
    agents = raw.get("agents")
    if (
        not isinstance(agents, list)
        or not agents
        or not all(isinstance(agent, str) and agent for agent in agents)
        or len(set(agents)) != len(agents)
    ):
        failures.append(
            f"{rel}: classification 'agents' must be a duplicate-free list of "
            f"agent names"
        )
        return None
    if set(agents) != {
        agent.removesuffix(".md")
        for agent in NAMESPACE_POLICIES["GITHUB_OAUTH"]["allow_agents"]
    }:
        failures.append(
            f"{rel}: classification 'agents' must be exactly the five "
            f"GITHUB_OAUTH allow agents; found {agents}"
        )
        return None
    if raw.get("reviewer_agent") != "code-reviewer":
        failures.append(
            f"{rel}: classification 'reviewer_agent' must be 'code-reviewer'"
        )
        return None
    if raw.get("unknown_disposition") != "deny":
        failures.append(
            f"{rel}: classification 'unknown_disposition' must be 'deny' "
            f"(fail-closed, a tool without a row counts as denied)"
        )
        return None
    rows = raw.get("tools")
    if not isinstance(rows, dict) or not rows:
        failures.append(f"{rel}: classification 'tools' must be a non-empty object")
        return None
    for tool, row in rows.items():
        if not isinstance(tool, str) or not tool:
            failures.append(f"{rel}: classification has an invalid tool name")
            return None
        if not isinstance(row, dict):
            failures.append(f"{rel}: classification row for '{tool}' must be an object")
            return None
        allowed = row.get("allowed_agents")
        if (
            not isinstance(allowed, list)
            or not all(isinstance(agent, str) and agent for agent in allowed)
            or len(set(allowed)) != len(allowed)
        ):
            failures.append(
                f"{rel}: classification row for '{tool}' must carry a "
                f"duplicate-free 'allowed_agents' list"
            )
            return None
        unknown_agents = sorted(set(allowed) - set(agents))
        if unknown_agents:
            failures.append(
                f"{rel}: classification row for '{tool}' names agent(s) "
                f"outside the five GITHUB_OAUTH agents: {unknown_agents}"
            )
            return None
        if row.get("reviewer") not in {"allow", "deny", "unavailable"}:
            failures.append(
                f"{rel}: classification row for '{tool}' must carry reviewer "
                f"disposition allow, deny or unavailable"
            )
            return None
    return raw


def check_tool_classification(
    inventory: dict[str, object] | None,
    classification: dict[str, object] | None,
    failures: list[str],
) -> None:
    """Assert the classification table agrees with the inventory and deny lists (#592)."""
    if inventory is None or classification is None:
        return
    rel = (
        Path("harness") / "config-validation" / "github-mcp-tool-classification.json"
    )
    raw_tools = classification.get("tools")
    if not isinstance(raw_tools, dict):
        return
    rows: dict[str, dict[str, object]] = {
        tool: row for tool, row in raw_tools.items() if isinstance(row, dict)
    }

    commands = inventory.get("commands")
    tools = inventory.get("tools")
    if not isinstance(commands, dict) or not isinstance(tools, list):
        return
    inventory_tools: set[str] = set(tools)
    for entry in commands.values():
        if isinstance(entry, list):
            inventory_tools.update(item for item in entry if isinstance(item, str))
    table_tools = set(rows)
    missing_rows = sorted(inventory_tools - table_tools)
    if missing_rows:
        failures.append(
            f"{rel}: inventory tool(s) without a classification row — unknown "
            f"counts as denied: {', '.join(missing_rows)} (#592 fail-closed)"
        )
    extra_rows = sorted(table_tools - inventory_tools)
    if extra_rows:
        failures.append(
            f"{rel}: classification row(s) name tool(s) absent from the "
            f"inventory: {', '.join(extra_rows)} (#592)"
        )

    five = set(NAMESPACE_POLICIES["GITHUB_OAUTH"]["allow_agents"])
    for agent_file, expected_denies in GITHUB_OAUTH_DENY_TOOLS.items():
        assert agent_file in five
        agent = agent_file.removesuffix(".md")
        derived_denies: set[str] = set()
        for tool, row in rows.items():
            allowed = row.get("allowed_agents")
            if not isinstance(allowed, list) or agent not in allowed:
                derived_denies.add(tool)
        expected_set = set(expected_denies)
        unlisted = sorted(derived_denies - expected_set)
        stale = sorted(expected_set - derived_denies)
        if unlisted:
            failures.append(
                f"{rel}: classification table denies {', '.join(unlisted)} to "
                f"{agent_file} but the per-agent deny list is missing them "
                f"(#592 both-direction agreement)"
            )
        if stale:
            failures.append(
                f"{rel}: per-agent deny list for {agent_file} denies "
                f"{', '.join(stale)} but the classification table allows them "
                f"(#592 both-direction agreement)"
            )

    reviewer_tools = set(tools)
    derived_reviewer_deny: set[str] = set()
    derived_reviewer_allow: set[str] = set()
    for tool, row in rows.items():
        disposition = row.get("reviewer")
        if tool not in reviewer_tools:
            if disposition != "unavailable":
                failures.append(
                    f"{rel}: classification row for '{tool}' is outside the "
                    f"reviewer toolsets and must be reviewer 'unavailable'"
                )
            continue
        if disposition == "unavailable":
            failures.append(
                f"{rel}: classification row for reviewer tool '{tool}' must be "
                f"'allow' or 'deny', not unavailable"
            )
        elif disposition == "deny":
            derived_reviewer_deny.add(tool)
        elif disposition == "allow":
            derived_reviewer_allow.add(tool)
    expected_reviewer_deny = GITHUB_CODE_REVIEWER_DENY_SET
    if derived_reviewer_deny != expected_reviewer_deny:
        unlisted = sorted(derived_reviewer_deny - expected_reviewer_deny)
        stale = sorted(expected_reviewer_deny - derived_reviewer_deny)
        if unlisted:
            failures.append(
                f"{rel}: classification table denies reviewer tool(s) "
                f"{', '.join(unlisted)} but the reviewer exclude/deny set is "
                f"missing them (#592 both-direction agreement)"
            )
        if stale:
            failures.append(
                f"{rel}: reviewer exclude/deny set denies {', '.join(stale)} "
                f"but the classification table allows them (#592 both-direction "
                f"agreement)"
            )
    expected_reviewer_allow = reviewer_tools - expected_reviewer_deny
    if derived_reviewer_allow != expected_reviewer_allow:
        unlisted = sorted(derived_reviewer_allow - expected_reviewer_allow)
        stale = sorted(expected_reviewer_allow - derived_reviewer_allow)
        if unlisted:
            failures.append(
                f"{rel}: classification table allows reviewer tool(s) "
                f"{', '.join(unlisted)} that the reviewer command excludes "
                f"(#592 both-direction agreement)"
            )
        if stale:
            failures.append(
                f"{rel}: reviewer-allowable tool(s) {', '.join(stale)} are "
                f"denied by the classification table (#592 both-direction "
                f"agreement)"
            )


def check_github_oauth_deny_inventory(
    inventory: dict[str, object] | None, failures: list[str]
) -> None:
    """Bind every GITHUB_OAUTH deny tool name to the v2.4.2-measured inventory (#576/#592)."""
    if inventory is None:
        return
    tools = inventory.get("tools")
    if not isinstance(tools, list):
        return
    known = {tool for tool in tools if isinstance(tool, str)}
    rel = (
        Path("harness")
        / "config-validation"
        / GITHUB_CODE_REVIEWER_REVIEW_INVENTORY
    )
    for agent, denies in GITHUB_OAUTH_DENY_TOOLS.items():
        unknown = [tool for tool in denies if tool not in known]
        if unknown:
            failures.append(
                f"{rel}: GITHUB_OAUTH deny tool(s) for {agent} not present in "
                f"the v2.4.2-measured tool inventory: {', '.join(unknown)} "
                f"(#576 fail-closed inventory binding)"
            )


def namespace_key_re(prefix: str) -> re.Pattern[str]:
    """Permission-key matcher for one namespace (pattern-drift detection).

    Requires the ``_`` separator so nested resource-deny lines such as
    ``INTERVALS: deny`` under ``opencode_list_mcp_resources`` are not mistaken
    for the tool namespace permission key (#635).
    """
    return re.compile(rf"^\s*({prefix}_[A-Za-z0-9_]*\*?):\s*(allow|deny)\s*$")


ANY_RULE_RE = re.compile(r"^\s*([A-Za-z0-9_*]+):\s*(allow|deny)\s*$")


def load_github_servers_fixture(
    root: Path, failures: list[str]
) -> dict[str, dict[str, object]] | None:
    """Load and bind the GitHub servers command+environment fixture (#573)."""
    path = root / "harness" / "config-validation" / GITHUB_SERVERS_FIXTURE
    rel = path.relative_to(root)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(
            f"{rel}: unreadable or invalid GitHub servers fixture ({exc}) "
            f"(#573 fail-closed pin)"
        )
        return None
    if not isinstance(raw, dict) or not isinstance(raw.get("servers"), dict):
        failures.append(
            f"{rel}: fixture must be an object with a 'servers' object (#573)"
        )
        return None
    servers = raw["servers"]
    assert isinstance(servers, dict)
    if set(servers) != set(GITHUB_SERVERS):
        failures.append(
            f"{rel}: fixture servers must be exactly {sorted(GITHUB_SERVERS)} "
            f"(#573/#581 — command+environment pin of the three remaining "
            f"GitHub servers); found {sorted(servers)}"
        )
        return None
    parsed: dict[str, dict[str, object]] = {}
    for name in GITHUB_SERVERS:
        entry = servers[name]
        if not isinstance(entry, dict):
            failures.append(f"{rel}: fixture server '{name}' must be an object")
            continue
        command = entry.get("command")
        environment = entry.get("environment")
        if (
            not isinstance(command, list)
            or not command
            or not all(isinstance(arg, str) for arg in command)
        ):
            failures.append(
                f"{rel}: fixture server '{name}' command must be a non-empty "
                f"list of strings (#573)"
            )
            continue
        if not isinstance(environment, dict) or not all(
            isinstance(key, str) and isinstance(value, str)
            for key, value in environment.items()
        ):
            failures.append(
                f"{rel}: fixture server '{name}' environment must be an object "
                f"of string values (#573)"
            )
            continue
        parsed[name] = {"command": list(command), "environment": environment}
    if len(parsed) != len(GITHUB_SERVERS):
        return None
    return parsed


SET_VALUED_CSV_FLAGS = ("--toolsets=", "--exclude-tools=")


def _pinned_command_shape(command: object) -> object:
    """Normalize a command list for fixture comparison.

    Set-valued CSV flags (``--toolsets=``, ``--exclude-tools=``) keep their
    existing set-equality semantics (reordered CSV passes); every other
    argument is compared verbatim and order-sensitively.
    """
    if not isinstance(command, list):
        return command
    shape: list[object] = []
    for arg in command:
        if isinstance(arg, str) and arg.startswith(SET_VALUED_CSV_FLAGS):
            flag, _sep, value = arg.partition("=")
            shape.append(f"{flag}={','.join(sorted(value.split(',')))}")
        else:
            shape.append(arg)
    return shape


def check_github_servers_fixture(
    mcp: dict,
    rel: Path,
    failures: list[str],
    servers: dict[str, dict[str, object]] | None,
) -> None:
    """Pin command and environment of the three remaining GitHub servers (#573 AC1/AC2)."""
    if servers is None:
        return
    for name in GITHUB_SERVERS:
        server = mcp.get(name)
        if not isinstance(server, dict):
            failures.append(
                f"{rel}: mcp '{name}' must exist — its command and environment "
                f"are pinned by {GITHUB_SERVERS_FIXTURE} (#573)"
            )
            continue
        command = server.get("command")
        if _pinned_command_shape(command) != _pinned_command_shape(
            servers[name]["command"]
        ):
            failures.append(
                f"{rel}: mcp '{name}' command must equal the {GITHUB_SERVERS_FIXTURE} "
                f"pin {servers[name]['command']!r} (#573); found {command!r}"
            )
        environment = server.get("environment")
        if environment != servers[name]["environment"]:
            failures.append(
                f"{rel}: mcp '{name}' environment must equal the "
                f"{GITHUB_SERVERS_FIXTURE} pin {servers[name]['environment']!r} "
                f"(#573); found {environment!r}"
            )


def check_github_oauth_server(mcp: dict, rel: Path, failures: list[str]) -> None:
    """Pin GITHUB_OAUTH argv and empty-override environment (#573, C1/C2)."""
    server = mcp.get("GITHUB_OAUTH")
    if not isinstance(server, dict):
        failures.append(
            f"{rel}: mcp 'GITHUB_OAUTH' must exist (#573, MADR-0035 — OAuth "
            f"evaluation server on the pinned binary)"
        )
        return
    if server.get("type") != "local":
        failures.append(
            f"{rel}: mcp 'GITHUB_OAUTH' must be type 'local' (#573); found "
            f"{server.get('type')!r}"
        )
    if server.get("enabled") is not True:
        failures.append(
            f"{rel}: mcp 'GITHUB_OAUTH' must be enabled: true (#573); found "
            f"{server.get('enabled')!r}"
        )
    command = server.get("command")
    if not isinstance(command, list):
        failures.append(
            f"{rel}: mcp 'GITHUB_OAUTH' command must be a list (#573); found "
            f"{command!r}"
        )
    else:
        args = [arg for arg in command if isinstance(arg, str)]
        for flag in GITHUB_OAUTH_FORBIDDEN_FLAGS:
            if any(arg == flag or arg.startswith(f"{flag}=") for arg in args):
                failures.append(
                    f"{rel}: mcp 'GITHUB_OAUTH' must NOT carry '{flag}' (#573, "
                    f"MADR-0035 C1 — exact argv pin); found {command!r}"
                )
        if command != list(GITHUB_OAUTH_COMMAND):
            failures.append(
                f"{rel}: mcp 'GITHUB_OAUTH' command must be exactly "
                f"{list(GITHUB_OAUTH_COMMAND)!r} (pinned binary path, 'stdio', "
                f"one --oauth-scopes argument with the merged scope set; any "
                f"other flag fails the gate, #573/MADR-0035 C1); found "
                f"{command!r}"
            )
    environment = server.get("environment")
    if not isinstance(environment, dict):
        failures.append(
            f"{rel}: mcp 'GITHUB_OAUTH' environment block must be an object "
            f"holding exactly GITHUB_PERSONAL_ACCESS_TOKEN: \"\" (#573, "
            f"MADR-0035 C2 — the empty override keeps the inherited PAT from "
            f"taking over); found {environment!r}"
        )
    else:
        keys = set(environment)
        if "GITHUB_PERSONAL_ACCESS_TOKEN" not in keys:
            failures.append(
                f"{rel}: mcp 'GITHUB_OAUTH' environment must contain the "
                f"defensive empty override GITHUB_PERSONAL_ACCESS_TOKEN: \"\" "
                f"(#573, MADR-0035 C2 — removing it silently falls back to the "
                f"inherited static PAT); found {environment!r}"
            )
        extra = sorted(keys - {"GITHUB_PERSONAL_ACCESS_TOKEN"})
        if extra:
            failures.append(
                f"{rel}: mcp 'GITHUB_OAUTH' environment must hold exactly one "
                f"key GITHUB_PERSONAL_ACCESS_TOKEN (#573, MADR-0035 C2); found "
                f"extra key(s) {extra}"
            )
        value = environment.get("GITHUB_PERSONAL_ACCESS_TOKEN")
        if "GITHUB_PERSONAL_ACCESS_TOKEN" in keys and value != "":
            failures.append(
                f"{rel}: mcp 'GITHUB_OAUTH' environment "
                f"GITHUB_PERSONAL_ACCESS_TOKEN must be the empty string "
                f"(#573, MADR-0035 C2 — a non-empty value is a token or makes "
                f"the server skip OAuth); found {value!r}"
            )


def _interval_glob_match(pattern: str, value: str) -> bool:
    regex = re.escape(pattern).replace(r"\*", ".*")
    return re.fullmatch(regex, value) is not None


def _expand_permission(
    permission: dict[str, object],
) -> list[tuple[str, str, str]]:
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


def _evaluate_intervals(
    root_permission: dict[str, object],
    agent_sequence: list[tuple[str, str]],
    tool_id: str,
) -> str:
    """Last-match-wins over OpenCode base allow + root + agent rules."""
    effect = "allow"
    for action, resource, rule_effect in _expand_permission(root_permission):
        if _interval_glob_match(action, tool_id) and _interval_glob_match(
            resource, "*"
        ):
            effect = rule_effect
    for key, value in agent_sequence:
        if _interval_glob_match(key, tool_id):
            effect = value
    return effect


def check_intervals_server_entry(
    mcp: dict[str, object], rel: Path, failures: list[str]
) -> None:
    """Pin the official remote INTERVALS entry (#635, MADR-0043 D1)."""
    server = mcp.get("INTERVALS")
    if not isinstance(server, dict):
        failures.append(
            f"{rel}: mcp 'INTERVALS' must exist as the official remote "
            f"Intervals.icu MCP Connector entry (#635, MADR-0043 D1)"
        )
        return
    extras = sorted(set(server) - INTERVALS_EXPECTED_KEYS)
    if extras:
        failures.append(
            f"{rel}: mcp 'INTERVALS' carries forbidden key(s) {extras} — the "
            "official remote entry must carry exactly type/url/enabled (no "
            "command/environment/oauth/headers, #635 MADR-0043 D1)"
        )
    missing = sorted(INTERVALS_EXPECTED_KEYS - set(server))
    if missing:
        failures.append(
            f"{rel}: mcp 'INTERVALS' missing key(s) {missing} (#635 MADR-0043 D1)"
        )
    if server.get("type") != "remote":
        failures.append(
            f"{rel}: mcp 'INTERVALS' type must be 'remote' (#635 MADR-0043 D1); "
            f"found {server.get('type')!r}"
        )
    if server.get("url") != INTERVALS_SERVER_URL:
        failures.append(
            f"{rel}: mcp 'INTERVALS' url must be exactly "
            f"'{INTERVALS_SERVER_URL}' (#635 MADR-0043 D1); found "
            f"{server.get('url')!r}"
        )
    if server.get("enabled") is not True:
        failures.append(
            f"{rel}: mcp 'INTERVALS' must be enabled: true (#635 MADR-0043 D1); "
            f"found {server.get('enabled')!r}"
        )


def check_intervals_resource_denies(
    permission: dict[str, object], rel: Path, failures: list[str]
) -> None:
    """Root MCP resource denies for INTERVALS; no skill rule (0 skills)."""
    for action, resource in (
        ("opencode_list_mcp_resources", "INTERVALS"),
        ("opencode_read_mcp_resource", "INTERVALS:*"),
    ):
        mapping = permission.get(action)
        if not isinstance(mapping, dict):
            failures.append(
                f"{rel}: missing '{action}' INTERVALS deny (required root MCP "
                f"resource deny, #635 MADR-0043 D2)"
            )
            continue
        value = mapping.get(resource)
        if value != "deny":
            failures.append(
                f"{rel}: '{action}' must deny '{resource}' (required root MCP "
                f"resource deny, #635 MADR-0043 D2); found {value!r}"
            )
        for key, effect in mapping.items():
            if isinstance(key, str) and "INTERVALS" in key and effect != "deny":
                failures.append(
                    f"{rel}: '{action}' entry '{key}' must be 'deny' — no "
                    "INTERVALS resource allow (fail-closed, #635)"
                )
    skill = permission.get("skill")
    if isinstance(skill, dict):
        for key in sorted(skill):
            if isinstance(key, str) and "INTERVALS" in key:
                failures.append(
                    f"{rel}: unexpected INTERVALS skill rule '{key}' — no "
                    "INTERVALS:* skills are advertised, so no skill rule is "
                    "added (#635 MADR-0043 D2)"
                )


def check_intervals_retired_secrets_absent(root: Path, failures: list[str]) -> None:
    """No retired Intervals API-key variable names in config or agent specs."""
    paths = [root / "opencode.jsonc", *sorted((root / "agents").glob("*.md"))]
    for path in paths:
        rel = path.relative_to(root)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            failures.append(f"{rel}: unreadable ({exc})")
            continue
        for forbidden in ("INTERVALS_API_KEY", "INTERVALS_ATHLETE_ID"):
            if forbidden in text:
                failures.append(
                    f"{rel}: retired secret name '{forbidden}' must not appear "
                    "— the official connector uses OAuth with no API key "
                    "(#635 MADR-0043 D1)"
                )


def load_intervals_classification(
    root: Path, failures: list[str]
) -> dict[str, object] | None:
    """Load and validate the committed 44-tool INTERVALS classification fixture."""
    path = root / "harness" / "config-validation" / INTERVALS_CLASSIFICATION
    rel = path.relative_to(root)
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_pairs
        )
    except _DuplicateKeyError as exc:
        failures.append(f"{rel}: {exc}")
        return None
    except (OSError, json.JSONDecodeError) as exc:
        failures.append(f"{rel}: unreadable or invalid INTERVALS fixture ({exc})")
        return None
    if not isinstance(raw, dict):
        failures.append(f"{rel}: INTERVALS fixture must be a JSON object")
        return None
    if raw.get("server") != "INTERVALS":
        failures.append(f"{rel}: fixture 'server' must be 'INTERVALS'")
    if raw.get("snapshot_date") != INTERVALS_SNAPSHOT_DATE:
        failures.append(
            f"{rel}: fixture 'snapshot_date' must be '{INTERVALS_SNAPSHOT_DATE}' "
            "(live tools/list snapshot date)"
        )
    if raw.get("snapshot_tool_count") != INTERVALS_SNAPSHOT_TOOL_COUNT:
        failures.append(
            f"{rel}: fixture 'snapshot_tool_count' must be "
            f"{INTERVALS_SNAPSHOT_TOOL_COUNT}"
        )
    if raw.get("unknown_disposition") != "deny":
        failures.append(
            f"{rel}: fixture 'unknown_disposition' must be 'deny' (fail-closed)"
        )
    if raw.get("agent") != "coach":
        failures.append(f"{rel}: fixture 'agent' must be 'coach'")
    if raw.get("coach_star_policy") != "deny":
        failures.append(
            f"{rel}: fixture 'coach_star_policy' must be 'deny' — all coach_* "
            "tools are denied by policy (unknown = deny)"
        )
    tools = raw.get("tools")
    if not isinstance(tools, dict) or not tools:
        failures.append(f"{rel}: fixture 'tools' must be a non-empty object")
        return None
    missing = sorted(INTERVALS_ALL_TOOLS - set(tools))
    extra = sorted(set(tools) - INTERVALS_ALL_TOOLS)
    if missing:
        failures.append(
            f"{rel}: missing live INTERVALS tool classification(s) {missing} "
            "(uncovered/gap tool)"
        )
    if extra:
        failures.append(
            f"{rel}: unclassified/unknown INTERVALS fixture tool(s) {extra} — "
            "the fixture must cover exactly the 44 live tools (2026-12-23)"
        )
    for tool, row in tools.items():
        if not isinstance(tool, str) or not tool:
            failures.append(f"{rel}: fixture has an invalid tool name")
            return None
        if not isinstance(row, dict):
            failures.append(f"{rel}: fixture row for '{tool}' must be an object")
            continue
        row_extra = sorted(set(row) - {"class", "coach"})
        if row_extra:
            failures.append(
                f"{rel}: fixture row for '{tool}' carries unexpected key(s) "
                f"{row_extra}"
            )
        tool_class = row.get("class")
        coach = row.get("coach")
        if tool_class not in INTERVALS_CLASSES:
            failures.append(
                f"{rel}: tool '{tool}' class must be one of "
                f"{list(INTERVALS_CLASSES)}; found {tool_class!r}"
            )
        elif tool in INTERVALS_TOOL_CLASSES and tool_class != INTERVALS_TOOL_CLASSES[tool]:
            failures.append(
                f"{rel}: tool '{tool}' class must be "
                f"'{INTERVALS_TOOL_CLASSES[tool]}' (#635 MADR-0043 D2); found "
                f"{tool_class!r}"
            )
        if coach not in {"allow", "deny"}:
            failures.append(
                f"{rel}: tool '{tool}' coach disposition must be allow or deny; "
                f"found {coach!r}"
            )
        elif tool in INTERVALS_ALL_TOOLS:
            expected = "allow" if tool in INTERVALS_ALLOW_SET else "deny"
            if coach != expected:
                failures.append(
                    f"{rel}: tool '{tool}' coach disposition must be "
                    f"'{expected}' (#635 MADR-0043 D2); found {coach!r}"
                )
    return raw


def check_intervals_agent_posture(
    agent: Path,
    rel: Path,
    rules: dict[str, str],
    failures: list[str],
) -> None:
    """Explicit @coach allow-list/ordered denies; other agents keep wildcard deny."""
    if agent.name != "coach.md":
        if "INTERVALS_*" not in rules:
            failures.append(
                f"{rel}: missing required permission key 'INTERVALS_*' "
                "(every non-coach agent must deny the INTERVALS namespace "
                "explicitly, #150/#635 MADR-0043 D2)"
            )
        elif rules["INTERVALS_*"] != "deny":
            failures.append(
                f"{rel}: 'INTERVALS_*' must be 'deny' (namespace-exclusivity "
                "invariant, #150/#635); found "
                f"'{rules['INTERVALS_*']}'"
            )
        for key in sorted(set(rules) - {"INTERVALS_*"}):
            failures.append(
                f"{rel}: unexpected INTERVALS permission key '{key}' — only "
                "INTERVALS_* is canonical for non-coach agents (pattern drift)"
            )
        return
    if "INTERVALS_*" in rules:
        failures.append(
            f"{rel}: 'INTERVALS_*' wildcard is forbidden for @coach — use the "
            "explicit tool allow-list with no wildcard allow (#635 MADR-0043 D2)"
        )
    for key in INTERVALS_ALLOW_KEYS:
        if key not in rules:
            failures.append(
                f"{rel}: missing required INTERVALS allow key '{key}' "
                "(explicit @coach allow-list, #635 MADR-0043 D2)"
            )
        elif rules[key] != "allow":
            failures.append(
                f"{rel}: '{key}' must be 'allow' (@coach explicit allow-list, "
                f"#635); found '{rules[key]}'"
            )
    for key in INTERVALS_DENY_KEYS:
        if key not in rules:
            failures.append(
                f"{rel}: missing required INTERVALS deny key '{key}' "
                "(explicit ordered deny, #635 MADR-0043 D2)"
            )
        elif rules[key] != "deny":
            failures.append(
                f"{rel}: '{key}' must be 'deny' (explicit ordered deny, "
                f"#635); found '{rules[key]}'"
            )
    allowed_keys = set(INTERVALS_ALLOW_KEYS) | set(INTERVALS_DENY_KEYS)
    for key in sorted(set(rules) - allowed_keys - {"INTERVALS_*"}):
        failures.append(
            f"{rel}: unexpected INTERVALS permission key '{key}' — only the "
            "44 classified tool keys are canonical for @coach (#635 MADR-0043 D2)"
        )
    sequence = agent_rule_sequence(agent, namespace_key_re("INTERVALS"))
    positions: dict[str, int] = {}
    for index, (key, _value) in enumerate(sequence):
        positions.setdefault(key, index)
    allow_positions = [positions[k] for k in INTERVALS_ALLOW_KEYS if k in positions]
    deny_positions = [positions[k] for k in INTERVALS_DENY_KEYS if k in positions]
    if allow_positions and deny_positions and max(allow_positions) > min(deny_positions):
        late_allows = sorted(
            key
            for key in INTERVALS_ALLOW_KEYS
            if key in positions and positions[key] > min(deny_positions)
        )
        failures.append(
            f"{rel}: all @coach INTERVALS explicit denies must appear after the "
            f"allow-list (last-match-wins order, #635 MADR-0043 D2); late "
            f"allow(s) {late_allows}"
        )
    previous = -1
    for key in INTERVALS_DENY_KEYS:
        if key not in positions:
            continue
        index = positions[key]
        if index < previous:
            failures.append(
                f"{rel}: INTERVALS deny order violated at '{key}' — the 16 "
                "denies must appear in the MADR-0043 D2 order (#635)"
            )
            break
        previous = index


def check_intervals_fixture_binding(root: Path, failures: list[str]) -> None:
    """Bidirectional fixture ↔ @coach rule binding (allow ∪ deny = fixture)."""
    path = root / "harness" / "config-validation" / INTERVALS_CLASSIFICATION
    rel = path.relative_to(root)
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_pairs
        )
    except (_DuplicateKeyError, OSError, json.JSONDecodeError):
        return
    if not isinstance(raw, dict) or not isinstance(raw.get("tools"), dict):
        return
    rows = raw["tools"]
    fixture_allow: set[str] = set()
    fixture_deny: set[str] = set()
    for tool, row in rows.items():
        if not isinstance(tool, str) or not isinstance(row, dict):
            continue
        if row.get("coach") == "allow":
            fixture_allow.add(f"INTERVALS_{tool}")
        elif row.get("coach") == "deny":
            fixture_deny.add(f"INTERVALS_{tool}")
    if fixture_allow & fixture_deny:
        failures.append(
            f"{rel}: fixture tool(s) both allow and deny: "
            f"{sorted(fixture_allow & fixture_deny)}"
        )
    fixture_all = fixture_allow | fixture_deny
    fixture_tool_keys = {f"INTERVALS_{tool}" for tool in rows if isinstance(tool, str)}
    if fixture_all != fixture_tool_keys:
        failures.append(
            f"{rel}: fixture allow ∪ deny must equal the fixture tool set "
            "(every tool classified exactly once)"
        )
    coach = root / "agents" / "coach.md"
    if not coach.is_file():
        return
    coach_rel = coach.relative_to(root)
    rules = agent_rules(coach, namespace_key_re("INTERVALS"))
    coach_allow = {key for key, value in rules.items() if value == "allow"}
    coach_deny = {key for key, value in rules.items() if value == "deny"}
    for label, derived, actual in (
        ("allow", fixture_allow, coach_allow),
        ("deny", fixture_deny, coach_deny),
    ):
        missing = sorted(derived - actual)
        extra = sorted(actual - derived)
        if missing:
            failures.append(
                f"{coach_rel}: missing INTERVALS {label} rule(s) for fixture "
                f"tool(s) {missing} (#635 bidirectional fixture binding)"
            )
        if extra:
            failures.append(
                f"{coach_rel}: INTERVALS {label} rule(s) {extra} not present in "
                "the classification fixture (#635 bidirectional fixture binding)"
            )
    unknown = sorted(set(rules) - fixture_tool_keys - {"INTERVALS_*"})
    if unknown:
        failures.append(
            f"{coach_rel}: INTERVALS rule(s) {unknown} outside the committed "
            "classification fixture (unknown = deny, #635)"
        )


def check_intervals_resolution(
    root: Path, permission: dict[str, object], failures: list[str]
) -> None:
    """Resolve every advertised INTERVALS tool ID + unknown probes per agent."""
    agents = sorted((root / "agents").glob("*.md"))
    probes = [f"INTERVALS_{tool}" for tool in sorted(INTERVALS_ALL_TOOLS)]
    probes += [INTERVALS_UNKNOWN_PROBE, INTERVALS_COACH_STAR_PROBE]
    for agent in agents:
        rel = agent.relative_to(root)
        sequence = agent_rule_sequence(agent, namespace_key_re("INTERVALS"))
        for tool_id in probes:
            if agent.name == "coach.md" and tool_id.startswith("INTERVALS_"):
                tool = tool_id.removeprefix("INTERVALS_")
                expected = "allow" if tool in INTERVALS_ALLOW_SET else "deny"
            else:
                expected = "deny"
            resolved = _evaluate_intervals(permission, sequence, tool_id)
            if resolved != expected:
                failures.append(
                    f"{rel}: resolved permission for '{tool_id}' must be "
                    f"'{expected}' (last-match-wins over root INTERVALS_*: deny "
                    f"+ @coach explicit rules, #635 MADR-0043 D2); got "
                    f"'{resolved}'"
                )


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
    # #586: no COACH_* permission key may remain at the root — the old and
    # the new name cannot coexist.
    retired_coach_keys = sorted(
        key for key in permission if key.startswith(RETIRED_COACH_PREFIX)
    )
    for key in retired_coach_keys:
        failures.append(
            f"{rel}: retired COACH permission key '{key}' must be removed — "
            f"the server was renamed to INTERVALS (#586); old and new names "
            f"cannot coexist"
        )
    # #573 (MADR-0035 C6): a root GITHUB_* wildcard matches every
    # GITHUB_OAUTH_<tool> tool ID and could re-widen the namespace for
    # built-in subagents; the governed GITHUB namespaces are denied by their
    # own canonical keys only.
    if "GITHUB_*" in permission:
        failures.append(
            f"{rel}: root permission must not declare 'GITHUB_*' — it would "
            f"match and could re-widen the governed GITHUB namespaces "
            f"(#573, MADR-0035 C6); found {permission['GITHUB_*']!r}"
        )
    # #581 (MADR-0037): GITHUB_SECURITY is retired — no root permission key
    # may carry the retired prefix (wildcard or tool-level).
    retired_keys = sorted(
        key
        for key in permission
        if key == GITHUB_SECURITY_PREFIX
        or key.startswith(f"{GITHUB_SECURITY_PREFIX}_")
    )
    for key in retired_keys:
        failures.append(
            f"{rel}: retired permission key '{key}' must be removed — the "
            f"GITHUB_SECURITY namespace is retired (#581, MADR-0037)"
        )
    # #500: the Coach MCP topology is part of the invariant — a permission-only
    # gate cannot see an all-disabled or duplicated COACH server set.
    mcp = data.get("mcp")
    if not isinstance(mcp, dict):
        failures.append(f"{rel}: missing root 'mcp' object")
        return
    # #581 (MADR-0037): GITHUB_SECURITY is retired — no server entry may carry
    # the retired prefix in the mcp block.
    for name in sorted(mcp):
        if name == GITHUB_SECURITY_PREFIX or name.startswith(
            f"{GITHUB_SECURITY_PREFIX}_"
        ):
            failures.append(
                f"{rel}: retired mcp server '{name}' must be removed — the "
                f"GITHUB_SECURITY namespace is retired (#581, MADR-0037)"
            )
    # #581 (MADR-0037): the GitHub server set is exactly the three remaining
    # servers — a re-added fourth entry fails.
    github_servers = sorted(name for name in mcp if name.startswith("GITHUB"))
    if github_servers != sorted(GITHUB_SERVERS):
        failures.append(
            f"{rel}: mcp GitHub server set must be exactly "
            f"{sorted(GITHUB_SERVERS)} (#581, MADR-0037); found {github_servers}"
        )
    # #586: the Coach server was renamed to INTERVALS — no server name
    # starting with COACH may remain, so the old and the new name cannot
    # coexist.
    retired_coach_servers = sorted(
        name for name in mcp if name.startswith(RETIRED_COACH_PREFIX)
    )
    for name in retired_coach_servers:
        failures.append(
            f"{rel}: mcp server name '{name}' must be removed — it starts "
            f"with COACH, and the server was renamed to INTERVALS (#586); old "
            f"and new names cannot coexist"
        )
    coach_servers = sorted(name for name in mcp if name.startswith("INTERVALS"))
    if coach_servers != ["INTERVALS"]:
        failures.append(
            f"{rel}: mcp Coach server set must be exactly ['INTERVALS'] "
            f"(renamed #586; dev→qa→main toggle retired, #500); found "
            f"{coach_servers}"
        )
    # #635 (MADR-0043 D1/D2): official remote Intervals.icu MCP Connector entry,
    # root MCP resource denies, retired secret names absent, and the committed
    # 44-tool classification fixture bound to @coach's explicit rules.
    check_intervals_server_entry(mcp, rel, failures)
    check_intervals_resource_denies(permission, rel, failures)
    check_intervals_retired_secrets_absent(root, failures)
    load_intervals_classification(root, failures)
    check_intervals_fixture_binding(root, failures)
    check_intervals_resolution(root, permission, failures)
    # #573 (MADR-0035): exact argv + empty-override environment of the OAuth
    # server, and the command+environment fixture pinning the three remaining
    # GitHub servers.
    servers_fixture = load_github_servers_fixture(root, failures)
    check_github_servers_fixture(mcp, rel, failures, servers_fixture)
    check_github_oauth_server(mcp, rel, failures)
    # #581 (MADR-0037): GITHUB stays present with enabled exactly false as the
    # rollback entry.
    check_github_disabled_server(mcp, rel, failures)
    # #526/#528: the reviewer server reads issues and denies/excludes every
    # non-review write tool, bound to the committed inventory fixture.
    inventory = load_reviewer_inventory(root, failures)
    check_github_code_reviewer_server(mcp, rel, failures, inventory)
    # #576 (MADR-0036): every GITHUB_OAUTH deny tool name must exist in the
    # v2.4.2-measured tool inventory (a typo fails closed).
    check_github_oauth_deny_inventory(inventory, failures)
    # #592 (MADR-0038): one committed classification table is the SSOT for the
    # per-agent GITHUB_OAUTH tool decisions and the reviewer exclude/deny set,
    # checked in both directions (unknown tool = deny; fail-closed).
    classification = load_tool_classification(root, failures)
    check_tool_classification(inventory, classification, failures)
    # #510: the OpenRouter server key is the /mcps display name AND the tool
    # namespace — a lowercase revert silently stops matching the deny baseline.
    if "OPENROUTER" not in mcp:
        failures.append(
            f"{rel}: mcp 'OPENROUTER' server must exist — the key is the "
            f"/mcps display name and the tool namespace (#510); found "
            f"{sorted(mcp)}"
        )


# #581 (MADR-0037): GITHUB is disabled but kept as the rollback entry — the
# entry must exist and its `enabled` must be exactly False.
def check_github_disabled_server(mcp: dict, rel: Path, failures: list[str]) -> None:
    """Assert GITHUB exists with enabled exactly false (#581, MADR-0037)."""
    server = mcp.get("GITHUB")
    if not isinstance(server, dict):
        failures.append(
            f"{rel}: mcp 'GITHUB' must exist with enabled: false — it is kept "
            f"disabled as the rollback entry (#581, MADR-0037); found missing"
        )
        return
    enabled = server.get("enabled")
    if enabled is not False:
        found = "missing" if "enabled" not in server else repr(enabled)
        failures.append(
            f"{rel}: mcp 'GITHUB' must have enabled: false exactly (disabled "
            f"rollback entry, #581, MADR-0037); found enabled {found}"
        )


# #526/#528 / MADR-0022 addenda (2026-12-13 / 2026-12-17): the reviewer server
# reads issues through the `issues` toolset, so its command flags are part of
# the invariant. Set equality (not string equality) keeps the CSV order free;
# the exact-set pin rejects any broadened or dropped toolset. `--read-only` is
# banned here (it would remove the mandatory PR review tools), `--features` is
# banned (feature flags can add tools outside the pinned enumeration), and
# `--lockdown-mode` is banned (no tools removed in the v2.4.2 measurement;
# content filter, not an authorization boundary). Exactly one
# `--exclude-tools=<16-name CSV>`
# mirrors the ordered permission deny set from the single gate-9 SSOT tuple.
GITHUB_CODE_REVIEWER_BINARY = "github-mcp-server"
GITHUB_CODE_REVIEWER_TOOLSETS = frozenset(
    {"context", "repos", "pull_requests", "issues"}
)


def check_github_code_reviewer_server(
    mcp: dict,
    rel: Path,
    failures: list[str],
    inventory: dict[str, object] | None = None,
) -> None:
    """Pin the GITHUB_CODE_REVIEWER command flags (#526/#528)."""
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
                f"equality; no extra, dropped or duplicate entry, #526/#528); "
                f"found {toolsets[0]!r}"
            )
    exclude_args = [
        arg
        for arg in args
        if arg == "--exclude-tools" or arg.startswith("--exclude-tools=")
    ]
    if len(exclude_args) != 1:
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must carry exactly one "
            f"'--exclude-tools=<csv>' argument (#528); found {exclude_args!r}"
        )
    elif not exclude_args[0].startswith("--exclude-tools="):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' --exclude-tools must use "
            f"'--exclude-tools=<csv>' (#528); found {exclude_args[0]!r}"
        )
    else:
        exclude_arg = exclude_args[0]
        entries = exclude_arg.split("=", 1)[1].split(",")
        if sorted(entries) != sorted(GITHUB_CODE_REVIEWER_DENY_TOOLS):
            failures.append(
                f"{rel}: mcp 'GITHUB_CODE_REVIEWER' --exclude-tools must be "
                f"set-equal to the 16-name gate-9 deny set "
                f"{','.join(GITHUB_CODE_REVIEWER_DENY_TOOLS)} (#528 single "
                f"SSOT); found {exclude_arg!r}"
            )
        excluded_review = sorted(
            GITHUB_CODE_REVIEWER_REVIEW_WRITE_TOOLS & set(entries)
        )
        if excluded_review:
            failures.append(
                f"{rel}: mcp 'GITHUB_CODE_REVIEWER' --exclude-tools must NOT "
                f"exclude the formal review-write tool(s) "
                f"{', '.join(excluded_review)} (#528); found {exclude_arg!r}"
            )
        if inventory is not None:
            fixture_tools = inventory.get("tools")
            non_review = inventory.get("non_review_write_set")
            if isinstance(fixture_tools, list) and isinstance(non_review, list):
                effective_advertised = set(fixture_tools) - set(entries)
                still_write = sorted(set(non_review) & effective_advertised)
                if still_write:
                    failures.append(
                        f"{rel}: mcp 'GITHUB_CODE_REVIEWER' --exclude-tools "
                        f"leaves non-review write tool(s) effective/advertised "
                        f"{', '.join(still_write)} — a typo'd or unknown "
                        f"exclude is silently ignored upstream (#528 "
                        f"fail-closed effect); found {exclude_arg!r}"
                    )
    if any(arg == "--read-only" or arg.startswith("--read-only=") for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must NOT carry '--read-only' "
            f"(process-wide read-only strips the mandatory PR review tools; "
            f"deny/exclude the 16 non-review write tools instead, #526/#528/#592); "
            f"found {command!r}"
        )
    if any(arg == "--features" or arg.startswith("--features=") for arg in args):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must NOT carry '--features' "
            f"(feature flags can add tools outside the pinned write-surface "
            f"enumeration, #526/#528); found {command!r}"
        )
    if any(
        arg == "--lockdown-mode" or arg.startswith("--lockdown-mode=")
        for arg in args
    ):
        failures.append(
            f"{rel}: mcp 'GITHUB_CODE_REVIEWER' must NOT carry "
            f"'--lockdown-mode' (no tools removed in the v2.4.2 measurement; "
            f"content filter, not an authorization boundary, #528); found "
            f"{command!r}"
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
                f"(required ordered tool-level deny; #526/#528/#576)"
            )
            continue
        index, value = positions[key]
        if value != "deny":
            failures.append(
                f"{rel}: '{key}' must be 'deny' (required tool-level deny; "
                f"#526/#528/#576); found '{value}'"
            )
            continue
        if allow_pos is None or index < allow_pos:
            failures.append(
                f"{rel}: '{key}' must appear after '{allow_key}: allow' "
                f"(fail-closed order, last-match-wins; #526/#528/#576)"
            )
            continue
        if index < previous:
            failures.append(
                f"{rel}: required deny order violated at '{key}' — the "
                f"{len(required)} denies must appear in the order "
                f"{', '.join(required)} (#526/#528/#576)"
            )
            continue
        previous = index


def check_github_rule_order(agent: Path, rel: Path, failures: list[str]) -> None:
    """Governed GitHub namespace rules follow GITHUB_* in file order (#576)."""
    sequence = agent_rule_sequence(agent, ANY_RULE_RE)
    github_positions = [
        index for index, (key, _value) in enumerate(sequence) if key == "GITHUB_*"
    ]
    if not github_positions:
        return
    github_index = github_positions[-1]
    for key in GITHUB_ORDER_GOVERNED_KEYS:
        positions = [
            index for index, (rule_key, _value) in enumerate(sequence) if rule_key == key
        ]
        if positions and positions[-1] < github_index:
            failures.append(
                f"{rel}: '{key}' must appear after 'GITHUB_*' "
                f"(last-match-wins order, #576, MADR-0036)"
            )


def _glob_matches(pattern: str, tool_id: str) -> bool:
    """Match one OpenCode permission pattern (``*`` wildcard) against a tool ID."""
    regex = re.escape(pattern).replace(r"\*", ".*")
    return re.fullmatch(regex, tool_id) is not None


def resolve_github_permission(
    sequence: list[tuple[str, str]], tool_id: str
) -> str | None:
    """Resolve a GitHub tool ID by last-match-wins over an agent's ordered rules."""
    resolved: str | None = None
    for key, value in sequence:
        if _glob_matches(key, tool_id):
            resolved = value
    return resolved


def expected_github_permission(agent_name: str, tool_id: str) -> str:
    """Expected resolved permission of a representative GitHub tool ID (#576)."""
    if tool_id.startswith("GITHUB_CODE_REVIEWER_"):
        if agent_name != "code-reviewer.md":
            return "deny"
        tool = tool_id.removeprefix("GITHUB_CODE_REVIEWER_")
        return "deny" if tool in GITHUB_CODE_REVIEWER_DENY_SET else "allow"
    if tool_id.startswith("GITHUB_OAUTH_"):
        if (
            agent_name
            not in NAMESPACE_POLICIES["GITHUB_OAUTH"]["allow_agents"]
        ):
            return "deny"
        tool = tool_id.removeprefix("GITHUB_OAUTH_")
        return (
            "deny"
            if tool in GITHUB_OAUTH_DENY_TOOLS.get(agent_name, ())
            else "allow"
        )
    if tool_id.startswith("GITHUB_"):
        # #581 (MADR-0037): GITHUB is disabled and every agent denies GITHUB_*.
        return "deny"
    raise ValueError(f"not a GitHub tool ID: {tool_id}")


def check_github_resolution(agent: Path, rel: Path, failures: list[str]) -> None:
    """Resolve representative tool IDs per agent over the remaining GitHub namespaces."""
    sequence = agent_rule_sequence(agent, ANY_RULE_RE)
    probes = list(GITHUB_RESOLUTION_PROBES)
    for tool in GITHUB_OAUTH_DENY_TOOLS.get(agent.name, ()):
        probes.append(f"GITHUB_OAUTH_{tool}")
    for tool_id in dict.fromkeys(probes):
        expected = expected_github_permission(agent.name, tool_id)
        resolved = resolve_github_permission(sequence, tool_id)
        if resolved != expected:
            failures.append(
                f"{rel}: resolved permission for '{tool_id}' must be "
                f"'{expected}' (last-match-wins over the GitHub rules, #576); "
                f"got '{resolved}'"
            )


RETIRED_GITHUB_SECURITY_KEY_RE = re.compile(
    rf"^\s*({GITHUB_SECURITY_PREFIX}[A-Za-z0-9_*]*)\s*:", re.MULTILINE
)


def check_github_retired_absent(agent: Path, rel: Path, failures: list[str]) -> None:
    """Assert no retired security-namespace key exists in an agent front-matter (#581)."""
    text = agent.read_text(encoding="utf-8")
    match = FRONT_MATTER_RE.match(text)
    if not match:
        return
    for key in RETIRED_GITHUB_SECURITY_KEY_RE.findall(match.group(1)):
        failures.append(
            f"{rel}: retired permission key '{key}' must be removed — the "
            f"GITHUB_SECURITY namespace is retired (#581, MADR-0037)"
        )


def check_github_wildcard_denied(agent: Path, rel: Path, failures: list[str]) -> None:
    """Assert the agent carries 'GITHUB_*: deny' and never allows it (#581)."""
    sequence = agent_rule_sequence(agent, ANY_RULE_RE)
    values = [value for key, value in sequence if key == "GITHUB_*"]
    if not values:
        failures.append(
            f"{rel}: must carry 'GITHUB_*: deny' — the disabled GITHUB rollback "
            f"entry stays denied in every agent (#581, MADR-0037)"
        )
    elif any(value != "deny" for value in values):
        failures.append(
            f"{rel}: 'GITHUB_*' must be 'deny' — no agent file may carry a "
            f"'GITHUB_*: allow' rule (#581, MADR-0037)"
        )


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
        check_github_rule_order(agent, rel, failures)
        check_github_resolution(agent, rel, failures)
        check_github_retired_absent(agent, rel, failures)
        check_github_wildcard_denied(agent, rel, failures)
        # #586: no COACH_* permission key may remain in any agent spec.
        for key in sorted(agent_rules(agent, namespace_key_re(RETIRED_COACH_PREFIX))):
            failures.append(
                f"{rel}: retired COACH permission key '{key}' must be removed — "
                f"the server was renamed to INTERVALS (#586); old and new "
                f"names cannot coexist"
            )
        for namespace, policy in NAMESPACE_POLICIES.items():
            rules = agent_rules(agent, namespace_key_re(namespace))
            if not rules and not has_front_matter:
                failures.append(f"{rel}: no YAML front-matter found")
            if namespace == "INTERVALS":
                # #635 (MADR-0043 D2): explicit @coach allow-list + ordered
                # denies; non-coach agents keep the wildcard deny only.
                check_intervals_agent_posture(agent, rel, rules, failures)
                continue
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
        f"{agent_count} agent spec(s) verified — INTERVALS_* is @coach-only "
        f"(#150, single official remote INTERVALS connector #500/#586/#635, "
        f"explicit allow-list + ordered denies + resource denies + fixture), "
        f"BROWSER_* is "
        f"@developer/@devops-only (#207), "
        f"OPENROUTER_* is @architect/@coach-only and GITHUB_CODE_REVIEWER_* "
        f"is @code-reviewer-only (#365, MADR-0008; formal-review-only surface "
        f"with the 16 ordered deny/exclude tools, v2.4.2-measured inventory, "
        f"flags pinned per #526/#528), GITHUB_OAUTH_* is allowed to the five "
        f"agents (#573/MADR-0035, #576/MADR-0036; governed rule order after "
        f"GITHUB_*, ordered per-agent tool denies bound to the v2.4.2-measured "
        f"inventory, last-match-wins resolution, exact argv and empty-override "
        f"environment pinned, three-entry command/environment fixture), GITHUB "
        f"is disabled ('enabled': false) as the rollback entry with GITHUB_*: "
        f"deny in every agent and the security-alert namespace retired with "
        f"prefix absence asserted (#581/MADR-0037); the GITHUB_ACTIONS and "
        f"GITHUB_PROJECTS namespaces retired with their servers "
        f"(MADR-0022, #401 / #400)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
