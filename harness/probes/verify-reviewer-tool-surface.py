#!/usr/bin/env python3
"""Read-only reviewer MCP tool-surface convergence probe (#528 AC5).

Pins the two independent layers of the reviewer write-surface reduction
(PO Option 1, MADR-0022 addendum 2026-12-17):

  | Configuration                    | MCP advertised | OpenCode effective |
  | Final command with 16 excludes   | 29             | 29                 |
  | Same toolsets without excludes   | 45             | 29                 |

Layer 1 (process): the configured reviewer MCP command is spawned over stdio
and asked only ``initialize`` / ``notifications/initialized`` / ``tools/list``
(never ``tools/call`` — no live writes). The same binary/toolsets are then
enumerated again with any ``--exclude-tools`` argument removed.

Layer 2 (OpenCode permission): ``opencode debug agents`` introspects the
resolved code-reviewer permission list; this probe evaluates the last-match-
wins rules against the advertised tool IDs.

The expected inventory comes from the committed tool-name-only fixture
(``harness/config-validation/reviewer-tool-inventory.json``), itself bound to
the install pin by gate 9. No token value, prefix, or hash is ever printed,
read from argv, or written to disk. Stdlib only.

Usage:
    python3 harness/probes/verify-reviewer-tool-surface.py [REPO_ROOT]
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

CONFIG_VALIDATION_DIR = Path(__file__).resolve().parents[1] / "config-validation"
sys.path.insert(0, str(CONFIG_VALIDATION_DIR))
from jsonc_utils import strip_jsonc  # noqa: E402

INVENTORY_REL = Path("harness") / "config-validation" / "reviewer-tool-inventory.json"
SERVER_NAME = "GITHUB_CODE_REVIEWER"
AGENT_ID = "code-reviewer"
TOOL_PREFIX = "GITHUB_CODE_REVIEWER_"
REQUEST_TIMEOUT_SECONDS = 15
OPENCODE_TIMEOUT_SECONDS = 30
ENV_PLACEHOLDER_RE = re.compile(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}")
SAFE_ENV_KEYS = ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL")


class ProbeError(Exception):
    """A fail-closed probe condition carrying an operator-facing message."""


def _expand_env_placeholders(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        resolved = os.environ.get(name)
        if not resolved:
            raise ProbeError(f"command placeholder {{env:{name}}} is unset")
        return resolved

    return ENV_PLACEHOLDER_RE.sub(replace, value)


def read_reviewer_command(root: Path) -> list[str]:
    """Read the configured GITHUB_CODE_REVIEWER command (read-only)."""
    config_path = root / "opencode.jsonc"
    try:
        data = json.loads(strip_jsonc(config_path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProbeError(f"unreadable or invalid opencode.jsonc ({exc})") from exc
    mcp = data.get("mcp") if isinstance(data, dict) else None
    server = mcp.get(SERVER_NAME) if isinstance(mcp, dict) else None
    command = server.get("command") if isinstance(server, dict) else None
    if (
        not isinstance(command, list)
        or not command
        or not all(isinstance(arg, str) and arg for arg in command)
    ):
        raise ProbeError(
            f"opencode.jsonc mcp.{SERVER_NAME}.command must be a non-empty "
            f"string list"
        )
    return [_expand_env_placeholders(arg) for arg in command]


def _fixture_list(raw: dict[str, object], key: str) -> list[str]:
    value = raw.get(key)
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) and item for item in value)
    ):
        raise ProbeError(
            f"{INVENTORY_REL}: fixture '{key}' must be a non-empty list of "
            f"tool-name strings"
        )
    return value


def load_fixture(root: Path) -> dict[str, object]:
    """Load and minimally validate the committed tool-name inventory fixture."""
    path = root / INVENTORY_REL
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProbeError(f"unreadable or invalid {INVENTORY_REL} ({exc})") from exc
    if not isinstance(raw, dict):
        raise ProbeError(f"{INVENTORY_REL}: fixture must be a JSON object")
    version = raw.get("mcp_version")
    if not isinstance(version, str) or not version:
        raise ProbeError(f"{INVENTORY_REL}: fixture 'mcp_version' must be a string")
    for key in (
        "toolsets",
        "tools",
        "review_write_tools",
        "non_review_write_set",
        "exclude_tools",
    ):
        _fixture_list(raw, key)
    return raw


def _read_jsonrpc_response(
    process: subprocess.Popen[str], request_id: int
) -> dict[str, object]:
    deadline = time.monotonic() + REQUEST_TIMEOUT_SECONDS
    assert process.stdout is not None
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ProbeError("timed out waiting for MCP tools/list response")
        ready, _, _ = select.select([process.stdout], [], [], remaining)
        if not ready:
            raise ProbeError("timed out waiting for MCP tools/list response")
        line = process.stdout.readline()
        if not line:
            raise ProbeError("MCP server closed stdout before tools/list response")
        stripped = line.strip()
        if not stripped:
            continue
        try:
            message = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ProbeError("MCP server emitted a non-JSON response") from exc
        if not isinstance(message, dict):
            raise ProbeError("MCP server emitted a non-object response")
        if message.get("id") != request_id:
            continue
        if "error" in message:
            raise ProbeError("MCP tools/list returned a JSON-RPC error")
        return message


def enumerate_tools(command: list[str]) -> set[str]:
    """Enumerate advertised MCP tool names over read-only stdio."""
    env = {key: os.environ[key] for key in SAFE_ENV_KEYS if key in os.environ}
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
        )
    except OSError as exc:
        raise ProbeError(f"could not start reviewer MCP command ({exc})") from exc
    assert process.stdin is not None
    try:
        messages = (
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "home-reviewer-tool-surface-probe", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        for message in messages:
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()
        response = _read_jsonrpc_response(process, 2)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
    result = response.get("result")
    tools = result.get("tools") if isinstance(result, dict) else None
    if not isinstance(tools, list):
        raise ProbeError("MCP tools/list result carries no tools array")
    names: set[str] = set()
    for tool in tools:
        if not isinstance(tool, dict) or not isinstance(tool.get("name"), str):
            raise ProbeError("MCP tools/list returned a malformed tool entry")
        names.add(tool["name"])
    if not names:
        raise ProbeError("MCP tools/list returned zero tools")
    return names


def strip_exclude_args(command: list[str]) -> list[str]:
    """Return the same command with --exclude-tools removed (toolsets only)."""
    exclude_args = [
        arg
        for arg in command
        if arg == "--exclude-tools" or arg.startswith("--exclude-tools=")
    ]
    if len(exclude_args) > 1:
        raise ProbeError("reviewer command carries more than one --exclude-tools")
    return [
        arg
        for arg in command
        if not (arg == "--exclude-tools" or arg.startswith("--exclude-tools="))
    ]


def read_opencode_permissions(root: Path) -> list[dict[str, object]]:
    """Introspect the resolved code-reviewer permissions via OpenCode."""
    opencode = shutil.which("opencode")
    if opencode is None:
        raise ProbeError(
            "opencode binary not found on PATH — cannot introspect the "
            "OpenCode permission layer"
        )
    env = dict(os.environ)
    env["OPENCODE_CONFIG"] = str(root / "opencode.jsonc")
    env["OPENCODE_CONFIG_DIR"] = str(root)
    try:
        completed = subprocess.run(
            [opencode, "debug", "agents"],
            capture_output=True,
            text=True,
            env=env,
            timeout=OPENCODE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ProbeError(f"opencode debug agents invocation failed ({exc})") from exc
    if completed.returncode != 0:
        raise ProbeError(
            f"opencode debug agents failed (exit {completed.returncode})"
        )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise ProbeError("opencode debug agents returned invalid JSON") from exc
    if not isinstance(payload, list):
        raise ProbeError("opencode debug agents payload is not a list")
    agent = next(
        (
            item
            for item in payload
            if isinstance(item, dict) and item.get("id") == AGENT_ID
        ),
        None,
    )
    permissions = agent.get("permissions") if isinstance(agent, dict) else None
    if not isinstance(permissions, list):
        raise ProbeError(
            f"opencode debug agents exposes no permission list for {AGENT_ID}"
        )
    return [rule for rule in permissions if isinstance(rule, dict)]


def resolve_effective_tools(
    advertised_tools: list[str] | set[str],
    permissions: list[dict[str, object]],
) -> list[str]:
    """Resolve callable MCP tools with ordered last-match-wins semantics."""
    effective: list[str] = []
    for tool in sorted(advertised_tools):
        tool_id = f"{TOOL_PREFIX}{tool}"
        matched_effect: str | None = None
        for rule in permissions:
            if not isinstance(rule, dict):
                continue
            action = rule.get("action")
            resource = rule.get("resource")
            effect = rule.get("effect")
            if not isinstance(action, str) or not isinstance(resource, str):
                continue
            if resource != "*":
                continue
            if fnmatch.fnmatchcase(tool_id, action):
                matched_effect = effect if isinstance(effect, str) else "deny"
        if matched_effect == "allow":
            effective.append(tool)
    return effective


def main(argv: list[str]) -> int:
    if "xtrace" in os.environ.get("SHELLOPTS", ""):
        print(
            "FAIL verify-reviewer-tool-surface: shell xtrace is active — "
            "re-run with tracing off",
            file=sys.stderr,
        )
        return 2
    root = (
        Path(argv[1]).resolve()
        if len(argv) > 1
        else Path(__file__).resolve().parents[2]
    )
    if not root.is_dir():
        print(f"error: REPO_ROOT is not a directory: {root}", file=sys.stderr)
        return 2
    try:
        command = read_reviewer_command(root)
        fixture = load_fixture(root)
        with_excludes_advertised = enumerate_tools(command)
        without_excludes_advertised = enumerate_tools(strip_exclude_args(command))
        permissions = read_opencode_permissions(root)
    except ProbeError as exc:
        print(f"FAIL verify-reviewer-tool-surface: {exc}", file=sys.stderr)
        return 2

    effective_with_excludes = resolve_effective_tools(
        with_excludes_advertised, permissions
    )
    effective_without_excludes = resolve_effective_tools(
        without_excludes_advertised, permissions
    )

    print(f"MCP advertised (with excludes): {len(with_excludes_advertised)}")
    print(f"OpenCode effective (with excludes): {len(effective_with_excludes)}")
    print(f"MCP advertised (without excludes): {len(without_excludes_advertised)}")
    print(
        f"OpenCode effective (without excludes): "
        f"{len(effective_without_excludes)}"
    )

    expected_tools = set(_fixture_list(fixture, "tools"))
    expected_excludes = set(_fixture_list(fixture, "exclude_tools"))
    expected_non_review = set(_fixture_list(fixture, "non_review_write_set"))
    expected_review = set(_fixture_list(fixture, "review_write_tools"))
    expected_final = expected_tools - expected_excludes
    if not expected_review <= expected_final:
        print(
            "FAIL verify-reviewer-tool-surface: fixture excludes strip a "
            "formal review-write tool",
            file=sys.stderr,
        )
        return 2
    if not expected_non_review.isdisjoint(expected_final):
        print(
            "FAIL verify-reviewer-tool-surface: fixture leaves a non-review "
            "write tool effective",
            file=sys.stderr,
        )
        return 2

    findings: list[str] = []
    if with_excludes_advertised != expected_final:
        missing = sorted(expected_final - with_excludes_advertised)
        extra = sorted(with_excludes_advertised - expected_final)
        findings.append(
            f"with-excludes advertised surface: expected "
            f"{len(expected_final)}, got {len(with_excludes_advertised)} "
            f"(missing {missing}, extra {extra})"
        )
    if without_excludes_advertised != expected_tools:
        missing = sorted(expected_tools - without_excludes_advertised)
        extra = sorted(without_excludes_advertised - expected_tools)
        findings.append(
            f"no-excludes advertised surface: expected {len(expected_tools)}, "
            f"got {len(without_excludes_advertised)} "
            f"(missing {missing}, extra {extra})"
        )
    if set(effective_with_excludes) != expected_final:
        findings.append(
            f"OpenCode effective (with excludes): expected "
            f"{len(expected_final)}, got {len(effective_with_excludes)}"
        )
    if set(effective_without_excludes) != expected_final:
        findings.append(
            f"OpenCode effective (without excludes): expected "
            f"{len(expected_final)}, got {len(effective_without_excludes)}"
        )
    if set(effective_with_excludes) != set(effective_without_excludes):
        findings.append("two-layer convergence failed: effective sets differ")

    if findings:
        print("FAIL verify-reviewer-tool-surface:", file=sys.stderr)
        for finding in findings:
            print(f"  {finding}", file=sys.stderr)
        return 1
    print(
        f"PASS verify-reviewer-tool-surface: "
        f"{len(effective_with_excludes)}/{len(expected_final)} with excludes; "
        f"{len(without_excludes_advertised)} advertised -> "
        f"{len(effective_without_excludes)} effective without excludes "
        f"(fixture {fixture.get('mcp_version')})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
