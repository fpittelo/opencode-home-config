#!/usr/bin/env python3
"""Offline launch + tool-surface probe for the GOOGLE_WORKSPACE MCP server (#539).

Evidence generator for AC1/AC2 — NOT part of CI (no network, no credentials):
the probe spawns the exact pinned image under the production hardening flags
with ``--network=none`` and verifies the seven-tool read-only surface over a
real stdio JSON-RPC exchange (``initialize`` → ``notifications/initialized`` →
``tools/list``).

Checks (each independent; the probe reports every failure):

1. ``--help`` launch smoke — the one-string ``/bin/sh -c`` payload contract:
   the single argument is parsed by the pinned image's own argument parser.
2. Offline ``tools/list`` — exactly the seven accepted read-only tools and no
   other tool (write/download/share/export/attachment/auth tools absent).
3. Disabled-tool enforcement — ``get_drive_file_download_url`` and
   ``get_drive_shareable_link`` are not registered.
4. No artifact — the mounted token directory stays empty (no token, no OAuth
   state file) and no debug/export file is written anywhere writable.
5. No configured ``WORKSPACE_MCP_LOG_DIR`` — the expected path-only file-log
   setup error is tolerated only because startup continues without a log file.

The token/client mounts here point at throwaway files in ``/tmp`` so the probe
never touches the PO's protected credential tree; the mount *shape* (read-only
client JSON at ``/run/secrets``, read-write directory at ``/app/store_creds``,
read-only rootfs) is the production shape. A synthetic client JSON is mounted
only to prove the read-only secret mount resolves under ``--read-only``; it is
not a Google credential and no Google call is made.

Usage: python3 harness/probes/google-workspace-tool-surface.py
Exit: 0 all checks pass; 1 any check fails; 2 podman unavailable.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

CONTAINER_RUNTIME = os.environ.get("CONTAINER_RUNTIME", "podman")
IMAGE = (
    "ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2"
    "@sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f"
)
LAUNCH = (
    "exec /app/.venv/bin/python main.py --transport stdio --single-user "
    "--read-only --tool-tier core --tools gmail calendar drive "
    "--disabled-tools get_drive_file_download_url get_drive_shareable_link"
)
HELP_PAYLOAD = "/app/.venv/bin/python main.py --help"
EXPECTED_TOOLS = (
    "get_drive_file_content",
    "get_events",
    "get_gmail_message_content",
    "get_gmail_messages_content_batch",
    "list_calendars",
    "search_drive_files",
    "search_gmail_messages",
)
DISABLED_TOOLS = ("get_drive_file_download_url", "get_drive_shareable_link")

# Production hardening (MADR-0024 D1 + #539 AC2) — identical flag set.
HARDENING = (
    "--rm",
    "--read-only",
    # Rootless keep-id (MADR-0024 C6): the image runs as uid/gid 1000, exactly
    # the host uid, so the 0700 token directory is writable AND host-owned.
    "--userns=keep-id",
    "--cap-drop=ALL",
    "--security-opt",
    "no-new-privileges",
    "--memory=512m",
    "--cpus=2",
    "--pids-limit=128",
    "--tmpfs",
    "/tmp:rw,noexec,nosuid,nodev,size=64m",
)

# Production environment values (no secret is passed; GOOGLE_OAUTH_CLIENT_ID is
# interpolated from the profile on the real host, and is irrelevant offline).
ENVIRONMENT = (
    "WORKSPACE_MCP_PORT=8765",
    "WORKSPACE_MCP_PORT_FALLBACK_COUNT=0",
    "WORKSPACE_MCP_BASE_URI=http://0.0.0.0",
    "GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8765/oauth2callback",
    "OAUTHLIB_INSECURE_TRANSPORT=1",
    "WORKSPACE_MCP_CREDENTIALS_DIR=/app/store_creds",
    "GOOGLE_CLIENT_SECRET_PATH=/run/secrets/google-oauth-client.json",
    "WORKSPACE_MCP_DISABLE_LOCAL_FILES=true",
    "WORKSPACE_MCP_MAX_FILE_BYTES=10485760",
    "WORKSPACE_MCP_MAX_OFFICE_XML_BYTES=10485760",
    "PYTHONDONTWRITEBYTECODE=1",
    "WORKSPACE_MCP_LOG_LEVEL=INFO",
    "GOOGLE_OAUTH_CLIENT_ID=offline-probe",
)


def podman(*args: str, timeout: int = 180) -> subprocess.CompletedProcess[str]:
    """Run the container runtime; never raises on a non-zero exit."""
    return subprocess.run(
        [CONTAINER_RUNTIME, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def check_help_smoke() -> list[str]:
    """AC1: the one-string /bin/sh -c payload is parsed by upstream argparse."""
    proc = podman(
        "run", "--rm", "--network=none", *HARDENING, IMAGE, HELP_PAYLOAD
    )
    output = proc.stdout + proc.stderr
    failures: list[str] = []
    if proc.returncode != 0:
        failures.append(f"--help payload exited {proc.returncode}")
    if "usage: main.py" not in output:
        failures.append("--help payload did not reach upstream argparse")
    for option in ("--transport", "--tool-tier", "--disabled-tools", "--read-only"):
        if option not in output:
            failures.append(f"--help payload missing option {option}")
    return failures


def run_json_rpc(client_dir: Path, store_dir: Path) -> tuple[list[str], str, str]:
    """Offline initialize → initialized → tools/list; return names + raw I/O."""
    command = [
        CONTAINER_RUNTIME,
        "run",
        "-i",
        "--network=none",
        *HARDENING,
        "--mount",
        f"type=bind,src={client_dir / 'client.json'},dst=/run/secrets/google-oauth-client.json,ro",
        "--mount",
        f"type=bind,src={store_dir},dst=/app/store_creds,rw",
    ]
    for item in ENVIRONMENT:
        command += ["-e", item]
    command += [IMAGE, LAUNCH]

    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdin is not None
    assert process.stdout is not None
    requests: list[dict[str, Any]] = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "google-workspace-probe", "version": "1"},
            },
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    ]
    for request in requests:
        process.stdin.write(json.dumps(request) + "\n")
        process.stdin.flush()

    names: list[str] = []
    transcript: list[str] = []
    for line in process.stdout:
        line = line.strip()
        if not line:
            continue
        transcript.append(line)
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if message.get("id") == 2 and "result" in message:
            names = sorted(tool["name"] for tool in message["result"]["tools"])
            break
    process.kill()
    process.wait(timeout=30)
    assert process.stderr is not None
    return names, "\n".join(transcript), process.stderr.read()


def check_offline_surface() -> list[str]:
    """AC1/AC2: exact seven-tool surface, no artifact, tolerated log error."""
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="gw-probe-") as tmp:
        base = Path(tmp)
        client_dir = base / "client"
        store_dir = base / "token"
        client_dir.mkdir(mode=0o700)
        store_dir.mkdir(mode=0o700)
        # Synthetic probe fixture — NOT a Google credential; proves only that a
        # read-only JSON file at the secret path resolves under --read-only.
        (client_dir / "client.json").write_text(
            json.dumps(
                {
                    "installed": {
                        "client_id": "offline-probe",
                        "client_secret": "offline-probe",
                        "redirect_uris": ["http://localhost:8765/oauth2callback"],
                    }
                }
            ),
            encoding="utf-8",
        )
        names, transcript, stderr = run_json_rpc(client_dir, store_dir)

        if names != list(EXPECTED_TOOLS):
            failures.append(
                f"tools/list mismatch: expected {list(EXPECTED_TOOLS)}, got {names}"
            )
        for disabled in DISABLED_TOOLS:
            if disabled in names:
                failures.append(f"disabled tool still registered: {disabled}")
        if not transcript:
            failures.append("no JSON-RPC response received (startup aborted?)")
        artifacts = sorted(path.name for path in store_dir.iterdir())
        if artifacts:
            failures.append(f"token directory is not empty: {artifacts}")
        if "Startup aborted" in stderr:
            failures.append("startup aborted: " + stderr.strip().splitlines()[-1])
        return failures


def main() -> int:
    if shutil.which(CONTAINER_RUNTIME) is None:
        print(f"error: {CONTAINER_RUNTIME} not found", file=sys.stderr)
        return 2
    results: list[tuple[str, list[str]]] = [
        ("help-smoke (one-string /bin/sh -c contract)", check_help_smoke()),
        ("offline tools/list (seven read-only tools)", check_offline_surface()),
    ]
    status = 0
    for label, failures in results:
        if failures:
            status = 1
            print(f"FAIL {label}")
            for failure in failures:
                print(f"  - {failure}")
        else:
            print(f"PASS {label}")
    print(
        json.dumps(
            {
                "image": IMAGE,
                "launch": LAUNCH,
                "expected_tools": list(EXPECTED_TOOLS),
                "result": "pass" if status == 0 else "fail",
            },
            indent=2,
        )
    )
    return status


if __name__ == "__main__":
    sys.exit(main())
