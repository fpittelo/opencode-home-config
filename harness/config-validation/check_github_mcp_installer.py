#!/usr/bin/env python3
"""Machine gate for the github-mcp-server installer and weekly timer (#592).

Enforces the static invariants of MADR-0038 / @cyber-security C1-C9, C12:

  1. ``install.sh`` carries NO version and NO checksum for github-mcp-server
     (no ``GITHUB_MCP_VERSION`` / ``GITHUB_MCP_TARBALL_SHA256`` literal) and
     calls the narrow installer ``install-github-mcp.sh``.
  2. ``install-github-mcp.sh`` is the single download/verification/activation
     path: fixed HTTPS release URLs, exact asset name in the checksums file,
     checksum verification BEFORE ``tar`` extracts anything; no build
     attestation step and no ``gh`` call (Product Owner decision 2026-12-18,
     residual R8 of MADR-0038); a lock (``flock``); a sandboxed tool-list
     check (``unshare -rn``); atomic activation with a rollback copy and a
     0600 local record; no version or checksum literal.
  3. Neither the installer nor the timer unit touches credentials, profile or
     configuration files or the OpenCode background service. The weekly
     systemd user timer runs ONLY the installer on a fixed weekly schedule and
     catches up a missed run (``Persistent=true``).

Usage: check_github_mcp_installer.py [REPO_ROOT]
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

INSTALL_SH = "install.sh"
INSTALLER = "install-github-mcp.sh"
VERSION_LITERAL_RE = re.compile(r"\b\d+\.\d+\.\d+\b")
SHA256_LITERAL_RE = re.compile(r"\b[0-9a-f]{64}\b")
GH_COMMAND_RE = re.compile(r"(?<![\w-])gh(?=\s)")

TIMER_SERVICE_BEGIN = 'cat > "$TIMER_SERVICE_PATH" <<EOF\n'
TIMER_UNIT_BEGIN = 'cat > "$TIMER_UNIT_PATH" <<EOF\n'

INSTALLER_FORBIDDEN = (
    "GITHUB_MCP_VERSION",
    "GITHUB_MCP_TARBALL_SHA256",
    "profiles.sh",
    "opencode.jsonc",
    ".secrets",
    "EnvironmentFile",
    "systemctl",
    "opencode service",
)

UNIT_FORBIDDEN = (
    "EnvironmentFile",
    "Environment=",
    "secrets",
    "profiles.sh",
    "opencode.jsonc",
    "restart",
    "systemctl",
    "opencode service",
    "install.sh",
)


def _extract_heredoc(text: str, begin: str) -> str | None:
    start = text.find(begin)
    if start < 0:
        return None
    body_start = start + len(begin)
    end = text.find("\nEOF\n", body_start)
    if end < 0:
        return None
    return text[body_start:end]


def _install_sh_findings(text: str) -> list[str]:
    findings: list[str] = []
    for needle in ("GITHUB_MCP_VERSION", "GITHUB_MCP_TARBALL_SHA256"):
        if needle in text:
            findings.append(
                f"{INSTALL_SH}: literal '{needle}' must not remain — the "
                "installer owns the release resolution (#592 AC1)"
            )
    if f'bash "$SCRIPT_DIR/{INSTALLER}"' not in text:
        findings.append(
            f"{INSTALL_SH}: must call the narrow installer with "
            f"'bash \"$SCRIPT_DIR/{INSTALLER}\"' (#592)"
        )
    for label, begin in (
        ("service", TIMER_SERVICE_BEGIN),
        ("timer", TIMER_UNIT_BEGIN),
    ):
        unit = _extract_heredoc(text, begin)
        if unit is None:
            findings.append(
                f"{INSTALL_SH}: timer {label} unit template not found (#592 AC4)"
            )
            continue
        for needle in UNIT_FORBIDDEN:
            if needle in unit:
                findings.append(
                    f"{INSTALL_SH}: timer {label} unit must not contain "
                    f"'{needle}' (narrow installer-only timer, #592 AC4)"
                )
        if label == "service":
            for needle in (
                f"ExecStart=$SCRIPT_DIR/{INSTALLER}",
                "Type=oneshot",
                "RuntimeMaxSec=",
                "NoNewPrivileges=yes",
            ):
                if needle not in unit:
                    findings.append(
                        f"{INSTALL_SH}: timer service unit missing '{needle}' "
                        "(#592 AC4)"
                    )
        else:
            for needle in (
                "OnCalendar=weekly",
                "Persistent=true",
                "WantedBy=timers.target",
            ):
                if needle not in unit:
                    findings.append(
                        f"{INSTALL_SH}: timer unit missing '{needle}' "
                        "(#592 AC4)"
                    )
    return findings


def _installer_findings(text: str) -> list[str]:
    findings: list[str] = []
    for needle in INSTALLER_FORBIDDEN:
        if needle in text:
            findings.append(
                f"{INSTALLER}: must not contain '{needle}' (narrow installer, "
                "no credential/config/service action, #592 AC4)"
            )
    required = (
        "set -euo pipefail",
        'https://api.github.com/repos/${UPSTREAM_REPO}/releases/latest',
        "https://github.com/${UPSTREAM_REPO}/releases/download/v${RELEASE_VERSION}",
        "github-mcp-server_Linux_x86_64.tar.gz",
        "github-mcp-server_${RELEASE_VERSION}_checksums.txt",
        "--proto '=https' --tlsv1.2",
        "sha256sum -c",
        "tar -xzf",
        "unshare",
        "-rn",
        "network isolation unavailable",
        "flock -n",
        "install -m 0755",
        "github-mcp-server.rollback",
        "github-mcp-installed.json",
        "0o600",
        "releases/latest",
    )
    for needle in required:
        if needle not in text:
            findings.append(f"{INSTALLER}: missing required construct '{needle}' (#592)")
    if VERSION_LITERAL_RE.search(text):
        findings.append(
            f"{INSTALLER}: version literal present — the installer must resolve "
            "the latest release, never pin a version (#592 AC1)"
        )
    if SHA256_LITERAL_RE.search(text):
        findings.append(
            f"{INSTALLER}: 64-hex checksum literal present — no checksum pin "
            "may remain (#592 AC1)"
        )
    if "attestation" in text.lower():
        findings.append(
            f"{INSTALLER}: must contain no build attestation step — Product "
            "Owner decision 2026-12-18 (residual R8, MADR-0038)"
        )
    if GH_COMMAND_RE.search(text):
        findings.append(
            f"{INSTALLER}: must not call the gh command — no attestation check "
            "and no gh dependency (residual R8, MADR-0038)"
        )
    checksum_pos = text.find("sha256sum -c")
    extract_pos = text.find("tar -xzf")
    if -1 not in (checksum_pos, extract_pos):
        if not (checksum_pos < extract_pos):
            findings.append(
                f"{INSTALLER}: verification order violated — checksum "
                "verification must precede extraction (#592 AC1)"
            )
    return findings


def check_repo(root: Path) -> list[str]:
    findings: list[str] = []
    install_path = root / INSTALL_SH
    installer_path = root / INSTALLER
    try:
        install_text = install_path.read_text(encoding="utf-8")
    except OSError as exc:
        findings.append(f"{INSTALL_SH}: unreadable/missing ({exc})")
        install_text = None
    try:
        installer_text = installer_path.read_text(encoding="utf-8")
    except OSError as exc:
        findings.append(f"{INSTALLER}: unreadable/missing ({exc})")
        installer_text = None
    if install_text is not None:
        findings.extend(_install_sh_findings(install_text))
    if installer_text is not None:
        findings.extend(_installer_findings(installer_text))
    return findings


def main(argv: list[str]) -> int:
    root = (
        Path(argv[1]).resolve()
        if len(argv) > 1
        else Path(__file__).resolve().parents[2]
    )
    if not root.is_dir():
        print(f"error: REPO_ROOT is not a directory: {root}", file=sys.stderr)
        return 1
    findings = check_repo(root)
    if findings:
        print(
            "FAIL check_github_mcp_installer: installer/timer invariant violated:"
        )
        for finding in findings:
            print(f"  {finding}")
        return 1
    print(
        "PASS check_github_mcp_installer: install.sh carries no github-mcp pin, "
        "install-github-mcp.sh verifies the checksum before extraction (no "
        "attestation step, no gh call — residual R8), locks and isolates the "
        "tool check, activates atomically with rollback and 0600 record, and "
        "the weekly timer runs only the installer (#592)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
