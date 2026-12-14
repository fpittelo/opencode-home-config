#!/usr/bin/env python3
"""Static server-contract gate for the GOOGLE_WORKSPACE MCP server (#539 AC2).

Pins, in one pass over ``opencode.jsonc``, every load-bearing value of the
read-only Google Workspace vertical slice:

  =========================  ===============================================
  Contract                   Pinned value
  =========================  ===============================================
  Upstream identity          ``ghcr.io/taylorwilsdon/google_workspace_mcp``
                             tag ``2.10.2`` + multi-arch index digest; no
                             ``latest``, fork, vendor or local build
  Launch payload             exactly ONE ``/bin/sh -c`` argument string
                             (``exec …``) selecting seven read-only tools
  Hardening                  ``--read-only``, ``--cap-drop=ALL``,
                             ``no-new-privileges``, ``--userns=keep-id``,
                             ``--memory=512m``, ``--cpus=2``,
                             ``--pids-limit=128``, hardened ``/tmp`` tmpfs
  Publication                exactly ``127.0.0.1:8765:8765`` (no wildcard,
                             no extra port)
  Mounts                     client JSON read-only at
                             ``/run/secrets/google-oauth-client.json`` +
                             token directory read-write at ``/app/store_creds``
                             — no other mount, no ``--volume``/``--mount``
  Environment allow set      the twelve fixed values plus the interpolated
                             ``GOOGLE_OAUTH_CLIENT_ID``
  Environment deny set       no client secret, no ``WORKSPACE_MCP_LOG_DIR``,
                             no OTel exporter, no stateless mode, no unknown
                             entry
  Port triple                ``WORKSPACE_MCP_PORT`` == published host port ==
                             published container port == redirect URL port,
                             ``WORKSPACE_MCP_PORT_FALLBACK_COUNT`` == 0
  Credential boundary        root ``read`` and ``edit`` deny
                             ``/home/frede/.config/opencode/google-workspace-mcp/**``
                             ordered AFTER the ``~/.config/opencode`` allow,
                             and the Bash path deny is preserved
  =========================  ===============================================

Every value is pinned to the issue's binding contract; mutation of any one of
them fails the gate (negative fixtures: ``test_check_google_workspace_contract.py``,
Tier B). The gate proves configuration intent only — it does not prove that
OpenCode, Podman, Google, or the upstream image behave as configured; the
offline launch/tool-surface probe (``harness/probes/google-workspace-tool-surface.py``)
and the PO-attested live checks (AC9) are the runtime witnesses.

Usage: check_google_workspace_contract.py [REPO_ROOT]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

from jsonc_utils import strip_jsonc

IMAGE_REF = (
    "ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2"
    "@sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f"
)
IMAGE_REPOSITORY = "google_workspace_mcp"

LAUNCH = (
    "exec /app/.venv/bin/python main.py --transport stdio --single-user "
    "--read-only --tool-tier core --tools gmail calendar drive "
    "--disabled-tools get_drive_file_download_url get_drive_shareable_link"
)
LAUNCH_TOOLS = ("gmail", "calendar", "drive")
LAUNCH_TIER = "core"
LAUNCH_DISABLED = (
    "get_drive_file_download_url",
    "get_drive_shareable_link",
)

CREDENTIAL_DIR = "{env:HOME}/.config/opencode/google-workspace-mcp"
CREDENTIAL_PATH = "/home/frede/.config/opencode/google-workspace-mcp"
CONFIG_DIR_ALLOW = "/home/frede/.config/opencode/**"
BASH_PATH_DENY = "*/.config/opencode*"

CLIENT_MOUNT = (
    f"{CREDENTIAL_DIR}/client_secret.json"
    ":/run/secrets/google-oauth-client.json:ro"
)
TOKEN_MOUNT = f"{CREDENTIAL_DIR}/credentials:/app/store_creds:rw"
MOUNTS = (CLIENT_MOUNT, TOKEN_MOUNT)

PUBLISHED_PORT = "127.0.0.1:8765:8765"
PORT = "8765"
REDIRECT_URI = f"http://localhost:{PORT}/oauth2callback"

# Fixed environment values (non-secret). GOOGLE_OAUTH_CLIENT_ID is the single
# interpolated entry and is validated separately.
REQUIRED_ENV: Mapping[str, str] = {
    "WORKSPACE_MCP_PORT": PORT,
    "WORKSPACE_MCP_PORT_FALLBACK_COUNT": "0",
    "WORKSPACE_MCP_BASE_URI": "http://0.0.0.0",
    "GOOGLE_OAUTH_REDIRECT_URI": REDIRECT_URI,
    "OAUTHLIB_INSECURE_TRANSPORT": "1",
    "WORKSPACE_MCP_CREDENTIALS_DIR": "/app/store_creds",
    "GOOGLE_CLIENT_SECRET_PATH": "/run/secrets/google-oauth-client.json",
    "WORKSPACE_MCP_DISABLE_LOCAL_FILES": "true",
    "WORKSPACE_MCP_MAX_FILE_BYTES": "10485760",
    "WORKSPACE_MCP_MAX_OFFICE_XML_BYTES": "10485760",
    "PYTHONDONTWRITEBYTECODE": "1",
    "WORKSPACE_MCP_LOG_LEVEL": "INFO",
}
INTERPOLATED_ENV = "GOOGLE_OAUTH_CLIENT_ID"
INTERPOLATION = f"{{env:{INTERPOLATED_ENV}}}"
ALLOWED_ENV = frozenset(REQUIRED_ENV) | {INTERPOLATED_ENV}

HARDENING_SEQUENCES: tuple[tuple[str, ...], ...] = (
    ("--read-only",),
    ("--cap-drop=ALL",),
    ("--security-opt", "no-new-privileges"),
    ("--userns=keep-id",),
    ("--memory=512m",),
    ("--cpus=2",),
    ("--pids-limit=128",),
    ("--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m"),
)
# Container-runtime flags that would widen the boundary beyond the contract.
FORBIDDEN_FLAGS = (
    "--privileged",
    "--device",
    "--env-file",
    "--network",
    "--net",
    "--mount",
    "--volume",
    "--userns=host",
    "--security-opt=label=disable",
    "--cap-add",
)


def sequence_present(command: Sequence[str], sequence: Sequence[str]) -> bool:
    """True when ``sequence`` appears contiguously in ``command``."""
    length = len(sequence)
    return any(
        list(command[index : index + length]) == list(sequence)
        for index in range(len(command) - length + 1)
    )


def flag_values(command: Sequence[str], flag: str) -> list[str]:
    """Values of ``flag <value>`` pairs, in order."""
    return [
        command[index + 1]
        for index, token in enumerate(command[:-1])
        if token == flag
    ]


def check_identity(command: Sequence[str], failures: list[str]) -> None:
    """Exact podman invocation, pull policy and upstream image reference."""
    if not command or command[0] != "podman":
        failures.append(
            "mcp.GOOGLE_WORKSPACE must spawn rootless 'podman' as command[0] "
            f"(MADR-0024 D1, #539); found {command[:1]!r}"
        )
    if len(command) < 2 or command[1] != "run":
        failures.append(
            "mcp.GOOGLE_WORKSPACE command[1] must be 'run' (#539); "
            f"found {command[1:2]!r}"
        )
    for token in ("-i", "--rm"):
        if token not in command:
            failures.append(
                f"mcp.GOOGLE_WORKSPACE is missing {token!r} — the stdio server "
                "must be interactive and ephemeral (#539)"
            )
    if "--pull=missing" not in command:
        failures.append(
            "mcp.GOOGLE_WORKSPACE is missing '--pull=missing' — the pinned "
            "image is pulled at install time and never refreshed implicitly "
            "(MADR-0002 D3, MADR-0024 D2, #539)"
        )
    image_tokens = [
        token
        for token in command
        if IMAGE_REPOSITORY in token or token.startswith("ghcr.io/")
    ]
    if image_tokens != [IMAGE_REF]:
        failures.append(
            "mcp.GOOGLE_WORKSPACE image reference must be exactly the pinned "
            f"tag+digest {IMAGE_REF!r} (no latest, fork, vendor or local "
            f"build, #539); found {image_tokens!r}"
        )
    elif command.count(IMAGE_REF) != 1:
        failures.append(
            "mcp.GOOGLE_WORKSPACE must reference the pinned image exactly once "
            f"(#539); found {command.count(IMAGE_REF)} occurrences"
        )


def check_launch(command: Sequence[str], failures: list[str]) -> None:
    """The one-string /bin/sh -c payload, its final position and its content."""
    payloads = [token for token in command if token == LAUNCH]
    if len(payloads) != 1:
        failures.append(
            "mcp.GOOGLE_WORKSPACE launch payload must be exactly ONE argument "
            "string (the /bin/sh -c contract — one array element per flag does "
            "not survive the entrypoint, #539); found "
            f"{len(payloads)} exact matches"
        )
    if not command or command[-1] != LAUNCH:
        failures.append(
            "mcp.GOOGLE_WORKSPACE launch payload must be the FINAL argument and "
            "must equal the pinned string exactly (image, then one payload, "
            f"nothing after it, #539); found {command[-1:]!r}"
        )
    if not LAUNCH.startswith("exec "):
        failures.append("launch payload must start with 'exec' (#539)")

    tokens = LAUNCH.split()
    for flag, expected, label in (
        ("--tools", LAUNCH_TOOLS, "tool selection"),
        ("--tool-tier", (LAUNCH_TIER,), "tool tier"),
        ("--disabled-tools", LAUNCH_DISABLED, "disabled-tool list"),
    ):
        if flag not in tokens:
            failures.append(f"launch payload is missing '{flag}' ({label}, #539)")
            continue
        start = tokens.index(flag) + 1
        values: list[str] = []
        for token in tokens[start:]:
            if token.startswith("--"):
                break
            values.append(token)
        if tuple(values) != expected:
            failures.append(
                f"launch payload {label} must be exactly "
                f"{' '.join(expected)!r} in that order (the multi-value "
                f"options consume the following tokens, #539); found "
                f"{' '.join(values)!r}"
            )


def check_hardening(command: Sequence[str], failures: list[str]) -> None:
    """Exact hardening flag set plus the banned widening flags."""
    for sequence in HARDENING_SEQUENCES:
        if not sequence_present(command, sequence):
            failures.append(
                "mcp.GOOGLE_WORKSPACE is missing the required hardening flag "
                f"{' '.join(sequence)!r} (#539 AC2: --read-only, --cap-drop=ALL, "
                "no-new-privileges, --userns=keep-id, --memory=512m, --cpus=2, "
                "--pids-limit=128, hardened /tmp tmpfs)"
            )
    for flag in FORBIDDEN_FLAGS:
        if any(token == flag or token.startswith(f"{flag}=") for token in command):
            failures.append(
                f"mcp.GOOGLE_WORKSPACE must not carry {flag!r} — it widens the "
                "container boundary beyond the accepted contract (#539 AC2)"
            )


def check_publication(command: Sequence[str], failures: list[str]) -> None:
    """Single loopback publication, no wildcard and no extra port."""
    published = flag_values(command, "-p") + flag_values(command, "--publish")
    if published != [PUBLISHED_PORT]:
        failures.append(
            "mcp.GOOGLE_WORKSPACE must publish exactly one port: "
            f"{PUBLISHED_PORT!r} (host loopback only, container port {PORT}, "
            f"no wildcard bind, no extra publication, #539); found {published!r}"
        )


def check_mounts(command: Sequence[str], failures: list[str]) -> None:
    """Exactly the two credential mounts, with the pinned read-only modes."""
    volumes = flag_values(command, "-v")
    if volumes != list(MOUNTS):
        failures.append(
            "mcp.GOOGLE_WORKSPACE mounts must be exactly the client JSON "
            f"read-only and the token directory read-write (#539); expected "
            f"{list(MOUNTS)!r}, found {volumes!r}"
        )
    for token in command:
        if token in {"--mount", "--volume", "--device", "--env-file"}:
            failures.append(
                f"mcp.GOOGLE_WORKSPACE must not use {token!r} — the mount "
                "surface is the two pinned '-v' entries only (#539 AC2)"
            )


def environment_pairs(
    command: Sequence[str], environment: Mapping[str, Any], failures: list[str]
) -> dict[str, str | None]:
    """Resolve ``-e KEY``/``-e KEY=VALUE`` pairs against the environment map."""
    resolved: dict[str, str | None] = {}
    for index, token in enumerate(command):
        if token not in {"-e", "--env"}:
            continue
        if index + 1 >= len(command):
            failures.append(
                "mcp.GOOGLE_WORKSPACE has a trailing '-e' with no variable "
                "(#539 AC2)"
            )
            continue
        entry = command[index + 1]
        if "=" in entry:
            key, value = entry.split("=", 1)
            resolved[key] = value
        else:
            mapped = environment.get(entry)
            resolved[entry] = mapped if isinstance(mapped, str) else None
    return resolved


def env_key_violation(key: str) -> str | None:
    """Deny-set finding for one environment key, if it is forbidden outright."""
    if key.endswith("_SECRET") or "CLIENT_SECRETS" in key:
        return (
            "mcp.GOOGLE_WORKSPACE must never receive the OAuth client secret "
            f"through the environment — found {key!r} (#539: the client JSON "
            "is mounted read-only instead)"
        )
    if "LOG_DIR" in key:
        return (
            "mcp.GOOGLE_WORKSPACE must not set WORKSPACE_MCP_LOG_DIR — the "
            "default log path is intentionally unwritable under the read-only "
            f"rootfs (#539); found {key!r}"
        )
    if "OTEL" in key:
        return (
            "mcp.GOOGLE_WORKSPACE must not configure an OTel exporter or "
            f"opt-in (#539); found {key!r}"
        )
    if "STATELESS" in key:
        return (
            "mcp.GOOGLE_WORKSPACE must not enable stateless mode — it is "
            f"incompatible with --single-user (#539); found {key!r}"
        )
    return None


def check_environment(
    command: Sequence[str], environment: Mapping[str, Any], failures: list[str]
) -> None:
    """Allow set, deny set and the fixed values of the container environment."""
    for key in environment:
        violation = env_key_violation(key)
        if violation is not None:
            failures.append(violation)
            continue
        if key not in ALLOWED_ENV:
            failures.append(
                f"mcp.GOOGLE_WORKSPACE environment entry {key!r} is not part of "
                "the allowed set — only the pinned fixed values plus the "
                f"interpolated {INTERPOLATED_ENV} may be configured (#539 AC2)"
            )
    if INTERPOLATED_ENV in environment and environment[INTERPOLATED_ENV] != INTERPOLATION:
        failures.append(
            f"mcp.GOOGLE_WORKSPACE environment {INTERPOLATED_ENV} must be the "
            f"profile interpolation {INTERPOLATION!r} (#539); found "
            f"{environment[INTERPOLATED_ENV]!r}"
        )

    resolved = environment_pairs(command, environment, failures)
    for key, value in resolved.items():
        violation = env_key_violation(key)
        if violation is not None:
            failures.append(violation)
            continue
        if key not in ALLOWED_ENV:
            failures.append(
                f"mcp.GOOGLE_WORKSPACE environment variable {key!r} is not part "
                f"of the allowed set (#539 AC2); allowed: "
                f"{sorted(ALLOWED_ENV)!r}"
            )
            continue
        if key == INTERPOLATED_ENV:
            if value != INTERPOLATION:
                failures.append(
                    f"mcp.GOOGLE_WORKSPACE must pass {INTERPOLATED_ENV} from the "
                    f"profile environment ({INTERPOLATION!r}, #539); found "
                    f"{value!r}"
                )
            continue
        expected = REQUIRED_ENV[key]
        if value != expected:
            hint = ""
            if key == "GOOGLE_OAUTH_REDIRECT_URI":
                hint = (
                    " — the loopback redirect contract is the fixed "
                    "http://localhost:8765/oauth2callback registration"
                )
            failures.append(
                f"mcp.GOOGLE_WORKSPACE {key} must be {expected!r}{hint} "
                f"(#539 AC2); found {value!r}"
            )

    for key in REQUIRED_ENV:
        if key not in resolved:
            failures.append(
                f"mcp.GOOGLE_WORKSPACE is missing the required environment "
                f"variable {key} (expected {REQUIRED_ENV[key]!r}, #539 AC2)"
            )
    if INTERPOLATED_ENV not in resolved:
        failures.append(
            "mcp.GOOGLE_WORKSPACE is missing the required environment variable "
            f"{INTERPOLATED_ENV} — the client ID is interpolated from the "
            "profile, never the secret (#539 AC2)"
        )

    port = resolved.get("WORKSPACE_MCP_PORT")
    fallback = resolved.get("WORKSPACE_MCP_PORT_FALLBACK_COUNT")
    redirect = resolved.get("GOOGLE_OAUTH_REDIRECT_URI") or ""
    if port is not None and port != PORT:
        failures.append(
            f"mcp.GOOGLE_WORKSPACE WORKSPACE_MCP_PORT must equal the published "
            f"and redirect port {PORT} (#539); found {port!r}"
        )
    if fallback is not None and fallback != "0":
        failures.append(
            "mcp.GOOGLE_WORKSPACE WORKSPACE_MCP_PORT_FALLBACK_COUNT must be "
            f"exactly '0' — no silent port fallback (#539); found {fallback!r}"
        )
    if port == PORT and f":{PORT}/" not in redirect:
        failures.append(
            "mcp.GOOGLE_WORKSPACE redirect URL port must equal the fixed "
            f"published port {PORT} (#539); found {redirect!r}"
        )


def check_credential_denies(permission: Mapping[str, Any], failures: list[str]) -> None:
    """Root read/edit denies on the credential tree, ordered after the allow."""
    deny_key = f"{CREDENTIAL_PATH}/**"
    for kind in ("read", "edit"):
        rules = permission.get(kind)
        if not isinstance(rules, dict):
            failures.append(f"opencode.jsonc permission.{kind} must be a mapping")
            continue
        if rules.get(deny_key) != "deny":
            failures.append(
                f"opencode.jsonc permission.{kind} must deny {deny_key!r} — the "
                "Google client JSON and token directory are credential "
                f"material (#539 AC2); found {rules.get(deny_key)!r}"
            )
            continue
        keys = list(rules)
        if CONFIG_DIR_ALLOW not in rules:
            failures.append(
                f"opencode.jsonc permission.{kind} must keep the "
                f"{CONFIG_DIR_ALLOW!r} allow entry (#539 AC2)"
            )
            continue
        if keys.index(deny_key) < keys.index(CONFIG_DIR_ALLOW):
            failures.append(
                f"opencode.jsonc permission.{kind}: the credential deny "
                f"{deny_key!r} must appear AFTER the {CONFIG_DIR_ALLOW!r} allow "
                "(last-match-wins order, #539 AC2)"
            )
    bash_rules = permission.get("bash")
    if not isinstance(bash_rules, dict) or bash_rules.get(BASH_PATH_DENY) != "deny":
        failures.append(
            "opencode.jsonc permission.bash must keep the path deny "
            f"{BASH_PATH_DENY!r} — the credential tree stays unreachable by "
            "shell commands (#539 AC2)"
        )


def check_config(root: Path) -> list[str]:
    """Validate the server block and the credential boundary; return findings."""
    failures: list[str] = []
    config_path = root / "opencode.jsonc"
    try:
        config = json.loads(strip_jsonc(config_path.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{config_path.name}: unreadable or invalid JSONC ({exc})"]
    if not isinstance(config, dict):
        return ["opencode.jsonc: root value must be an object"]

    permission = config.get("permission")
    if not isinstance(permission, dict):
        return ["opencode.jsonc: missing root 'permission' object"]
    check_credential_denies(permission, failures)

    mcp = config.get("mcp")
    server = mcp.get("GOOGLE_WORKSPACE") if isinstance(mcp, dict) else None
    if not isinstance(server, dict):
        failures.append(
            "opencode.jsonc: mcp.GOOGLE_WORKSPACE server must exist (#539 AC1)"
        )
        return failures
    if server.get("type") != "local":
        failures.append(
            "mcp.GOOGLE_WORKSPACE type must be 'local' — stdio container "
            f"(#539); found {server.get('type')!r}"
        )
    if server.get("enabled") is not True:
        failures.append(
            "mcp.GOOGLE_WORKSPACE must be enabled: true (#539); found "
            f"{server.get('enabled')!r}"
        )
    command = server.get("command")
    if not isinstance(command, list) or not all(
        isinstance(token, str) for token in command
    ):
        failures.append("mcp.GOOGLE_WORKSPACE command must be a list of strings")
        return failures
    environment = server.get("environment") or {}
    if not isinstance(environment, dict):
        failures.append("mcp.GOOGLE_WORKSPACE environment must be a mapping")
        return failures

    check_identity(command, failures)
    check_launch(command, failures)
    check_hardening(command, failures)
    check_publication(command, failures)
    check_mounts(command, failures)
    check_environment(command, environment, failures)
    return failures


def main(argv: list[str]) -> int:
    root = (
        Path(argv[1]).resolve()
        if len(argv) > 1
        else Path(__file__).resolve().parents[2]
    )
    if not root.is_dir():
        print(f"error: REPO_ROOT is not a directory: {root}", file=sys.stderr)
        return 1
    failures = check_config(root)
    if failures:
        print(
            "FAIL check_google_workspace_contract: GOOGLE_WORKSPACE server "
            "contract violated (#539 AC2):"
        )
        for failure in failures:
            print(f"  {failure}")
        return 1
    print(
        "PASS check_google_workspace_contract: GOOGLE_WORKSPACE pinned to "
        "google_workspace_mcp 2.10.2 by digest, one /bin/sh -c launch payload "
        "(seven read-only tools), full Podman hardening + keep-id, single "
        "loopback publication, two credential mounts, pinned environment "
        "allow/deny set, and the read/edit/bash credential denies (#539)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
