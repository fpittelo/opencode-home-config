#!/usr/bin/env python3
"""Regression tests for check_github_mcp_installer.py (#592).

stdlib unittest only, no network, no container. Fixture cases copy the real
``install.sh`` and ``install-github-mcp.sh`` into a throwaway repository tree
and mutate one invariant at a time; the last case runs the CLI against this
repository as the positive control.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_github_mcp_installer as checker  # noqa: E402

SCRIPT = Path(__file__).resolve().parent / "check_github_mcp_installer.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
REAL_INSTALL = (REPO_ROOT / "install.sh").read_text(encoding="utf-8")
REAL_INSTALLER = (REPO_ROOT / "install-github-mcp.sh").read_text(encoding="utf-8")


def build_repo(install: str = REAL_INSTALL, installer: str = REAL_INSTALLER) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "install.sh").write_text(install, encoding="utf-8")
    (root / "install-github-mcp.sh").write_text(installer, encoding="utf-8")
    return root


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


class InstallerCheckerTests(unittest.TestCase):
    def assert_fails(self, proc: subprocess.CompletedProcess[str], *fragments: str) -> None:
        output = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, 1, output)
        for fragment in fragments:
            self.assertIn(fragment, output)

    def test_real_repository_passes(self) -> None:
        proc = run_checker(REPO_ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PASS check_github_mcp_installer", proc.stdout)

    def test_pin_literal_reintroduced_in_install_fails(self) -> None:
        mutated = REAL_INSTALL.replace(
            'bash "$SCRIPT_DIR/install-github-mcp.sh"',
            'GITHUB_MCP_VERSION="2.4.1"\nbash "$SCRIPT_DIR/install-github-mcp.sh"',
        )
        self.assert_fails(
            run_checker(build_repo(install=mutated)),
            "GITHUB_MCP_VERSION",
            "install.sh",
        )

    def test_checksum_literal_reintroduced_in_install_fails(self) -> None:
        mutated = REAL_INSTALL.replace(
            'bash "$SCRIPT_DIR/install-github-mcp.sh"',
            'GITHUB_MCP_TARBALL_SHA256="' + "a" * 64 + '"\n'
            'bash "$SCRIPT_DIR/install-github-mcp.sh"',
        )
        self.assert_fails(run_checker(build_repo(install=mutated)), "GITHUB_MCP_TARBALL_SHA256")

    def test_missing_installer_call_fails(self) -> None:
        mutated = REAL_INSTALL.replace(
            'bash "$SCRIPT_DIR/install-github-mcp.sh"', "true", 1
        )
        self.assert_fails(
            run_checker(build_repo(install=mutated)),
            "install-github-mcp.sh",
        )

    def test_timer_unit_mutations_fail(self) -> None:
        mutations = {
            "environment-file": ("NoNewPrivileges=yes", "EnvironmentFile=/x"),
            "secret": ("Type=oneshot", "Environment=SECRET=1"),
            "restart": ("NoNewPrivileges=yes", "Restart=always"),
            "install-sh": (
                "ExecStart=$SCRIPT_DIR/install-github-mcp.sh",
                "ExecStart=$SCRIPT_DIR/install.sh",
            ),
            "not-persistent": ("\nPersistent=true\n", "\nPersistent=false\n"),
            "not-weekly": ("\nOnCalendar=weekly\n", "\nOnCalendar=daily\n"),
        }
        for label, (old, new) in mutations.items():
            with self.subTest(mutation=label):
                assert old in REAL_INSTALL, label
                self.assert_fails(
                    run_checker(
                        build_repo(install=REAL_INSTALL.replace(old, new, 1))
                    ),
                    "timer",
                )

    def test_attestation_step_or_gh_call_reintroduced_fails(self) -> None:
        for label, line in (
            ("attestation", 'verify() { gh attestation verify "$1"; }\n'),
            ("gh-call", 'check() { gh release view; }\n'),
        ):
            with self.subTest(variant=label):
                mutated = REAL_INSTALLER.replace(
                    "set -euo pipefail\n", "set -euo pipefail\n" + line, 1
                )
                self.assert_fails(
                    run_checker(build_repo(installer=mutated)),
                    "no build attestation" if label == "attestation" else "must not call the gh command",
                )

    def test_installer_verification_order_violation_fails(self) -> None:
        mutated = REAL_INSTALLER.replace(
            'PUBLISHED_SHA256="$(awk',
            'tar -xzf "$TMP_DIR/$ARTIFACT" -C "$TMP_DIR"\n'
            'PUBLISHED_SHA256="$(awk',
            1,
        )
        self.assert_fails(
            run_checker(build_repo(installer=mutated)),
            "verification order",
        )

    def test_installer_version_or_sha_literal_fails(self) -> None:
        for label, line in (
            ("version", 'PINNED_VERSION="2.4.1"\n'),
            ("sha", "PINNED_SHA=\"" + "b" * 64 + "\"\n"),
        ):
            with self.subTest(literal=label):
                mutated = "#!/usr/bin/env bash\nset -euo pipefail\n" + line + REAL_INSTALLER
                self.assert_fails(
                    run_checker(build_repo(installer=mutated)),
                    "literal",
                )

    def test_installer_forbidden_action_fails(self) -> None:
        for needle in ("systemctl", "profiles.sh", "opencode.jsonc"):
            with self.subTest(needle=needle):
                mutated = REAL_INSTALLER + f"\n# {needle}\n"
                self.assert_fails(
                    run_checker(build_repo(installer=mutated)),
                    needle,
                )

    def test_installer_missing_network_isolation_fails(self) -> None:
        mutated = REAL_INSTALLER.replace("unshare", "no-isolation")
        self.assert_fails(
            run_checker(build_repo(installer=mutated)),
            "unshare",
        )


if __name__ == "__main__":
    unittest.main()
