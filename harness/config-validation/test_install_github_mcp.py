#!/usr/bin/env python3
"""Behavioral tests for install-github-mcp.sh and its install.sh wiring (#592).

stdlib unittest only. No network: curl is stubbed to serve a local fixture
release directory, gh and unshare are stubbed, and the candidate binary is a
fake MCP stdio server that answers only initialize + tools/list. The tests
cover success (atomic activation, rollback copy, 0600 record), rejected
checksum, missing asset, failed attestation, missing gh, prerelease/draft/
malformed tag, added/removed tool, missing network isolation, equal-version
no-op, downgrade no-op, run lock, and the narrow installer/timer invariants.
"""
from __future__ import annotations

import fcntl
import hashlib
import io
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER = REPO_ROOT / "install-github-mcp.sh"
INSTALL_SH = REPO_ROOT / "install.sh"
INVENTORY = json.loads(
    (REPO_ROOT / "harness" / "config-validation" / "reviewer-tool-inventory.json").read_text(
        encoding="utf-8"
    )
)

ASSET = "github-mcp-server_Linux_x86_64.tar.gz"
FAKE_BINARY_TEMPLATE = '''#!/usr/bin/env python3
import json
import sys

LISTS = __LISTS__
args = sys.argv[1:]
if "--version" in args:
    print("Version: 2.4.1")
    sys.exit(0)
excludes = set()
for arg in args:
    if arg.startswith("--exclude-tools="):
        excludes = set(arg.split("=", 1)[1].split(","))
if excludes:
    tools = [tool for tool in LISTS["reviewer_tools"] if tool not in excludes]
elif any(arg.startswith("--oauth-scopes=") for arg in args):
    tools = LISTS["GITHUB_OAUTH"]
else:
    tools = LISTS["GITHUB"]
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    message = json.loads(line)
    if message.get("id") == 2:
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": 2,
            "result": {"tools": [{"name": name} for name in tools]},
        }) + "\\n")
        sys.stdout.flush()
        break
'''

BASE_TOOLS = (
    "awk",
    "bash",
    "cat",
    "chmod",
    "cp",
    "dirname",
    "flock",
    "grep",
    "gzip",
    "head",
    "install",
    "ln",
    "mkdir",
    "mktemp",
    "mv",
    "python3",
    "rm",
    "sed",
    "sha256sum",
    "sort",
    "tail",
    "tar",
    "true",
    "uname",
    "wc",
)


class InstallerTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.release_dir = self.root / "release"
        self.release_dir.mkdir()
        self.state_dir = self.home / ".local" / "state" / "opencode-home"
        self.bin_path = self.home / ".local" / "bin" / "github-mcp-server"
        self.record_path = self.state_dir / "github-mcp-installed.json"
        self.rollback_path = self.state_dir / "github-mcp-server.rollback"
        self.marker_path = self.state_dir / "github-mcp-held-back"

        self.curl_log = self.root / "curl.log"
        self.gh_log = self.root / "gh.log"
        self.unshare_log = self.root / "unshare.log"
        for tool in BASE_TOOLS:
            resolved = shutil.which(tool)
            assert resolved is not None, tool
            os.symlink(resolved, self.bin_dir / tool)

    # -- fixture builders -------------------------------------------------

    def write_executable(self, path: Path, content: str) -> None:
        path.write_text(content, encoding="utf-8")
        os.chmod(path, 0o755)

    def install_previous_binary(self, version: str = "2.2.0") -> bytes:
        content = f"#!/bin/sh\necho 'Version: {version}'\n".encode()
        self.bin_path.parent.mkdir(parents=True, exist_ok=True)
        self.bin_path.write_bytes(content)
        os.chmod(self.bin_path, 0o755)
        return content

    def seed_state(self) -> tuple[bytes, bytes]:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.state_dir, 0o700)
        record = b'{"version": "2.2.0", "sentinel": true}\n'
        rollback = b"previous-rollback-sentinel"
        self.record_path.write_bytes(record)
        os.chmod(self.record_path, 0o600)
        self.rollback_path.write_bytes(rollback)
        os.chmod(self.rollback_path, 0o755)
        return record, rollback

    def build_release(
        self,
        *,
        tag: str = "v2.4.1",
        draft: bool = False,
        prerelease: bool = False,
        add_tool: str | None = None,
        remove_tool: str | None = None,
        wrong_checksum: bool = False,
        missing_asset: bool = False,
        corrupt_tarball: bool = False,
    ) -> dict[str, object]:
        version = tag[1:] if tag.startswith("v") else tag
        lists = {
            "GITHUB": list(INVENTORY["commands"]["GITHUB"]),
            "GITHUB_OAUTH": list(INVENTORY["commands"]["GITHUB_OAUTH"]),
            "reviewer_tools": list(INVENTORY["tools"]),
        }
        if add_tool is not None:
            for values in lists.values():
                values.append(add_tool)
        if remove_tool is not None:
            for key, values in lists.items():
                lists[key] = [tool for tool in values if tool != remove_tool]
        binary = self.release_dir / "github-mcp-server"
        self.write_executable(
            binary,
            FAKE_BINARY_TEMPLATE.replace("__LISTS__", json.dumps(lists)),
        )
        tarball = self.release_dir / ASSET
        with tarfile.open(tarball, "w:gz") as archive:
            archive.add(binary, arcname="github-mcp-server")
        data = tarball.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if corrupt_tarball:
            tarball.write_bytes(data + b"corrupt")
        checksums_lines = []
        if not missing_asset:
            checksums_lines.append(
                f"{'0' * 64 if wrong_checksum else sha}  {ASSET}"
            )
        checksums_lines.append(
            f"{'1' * 64}  github-mcp-server_Darwin_arm64.tar.gz"
        )
        (self.release_dir / f"github-mcp-server_{version}_checksums.txt").write_text(
            "\n".join(checksums_lines) + "\n", encoding="utf-8"
        )
        (self.release_dir / "release.json").write_text(
            json.dumps(
                {"tag_name": tag, "draft": draft, "prerelease": prerelease}
            ),
            encoding="utf-8",
        )
        return {"sha256": sha, "binary": binary.read_bytes()}

    def write_stubs(
        self,
        *,
        gh_mode: str = "ok",
        unshare_mode: str = "ok",
        include_gh: bool = True,
    ) -> None:
        curl = f'''#!/bin/sh
out=""
url=""
prev=""
for arg in "$@"; do
  if [ "$prev" = "-o" ]; then out="$arg"; fi
  prev="$arg"
  url="$arg"
done
printf '%s\\n' "$url" >> {shlex.quote(str(self.curl_log))}
case "$url" in
  */releases/latest) cp {shlex.quote(str(self.release_dir / "release.json"))} "$out" ;;
  *github-mcp-server_Linux_x86_64.tar.gz) cp {shlex.quote(str(self.release_dir / ASSET))} "$out" ;;
  *checksums.txt) cp {shlex.quote(str(self.release_dir / "github-mcp-server_2.4.1_checksums.txt"))} "$out" ;;
  *) exit 22 ;;
esac
'''
        self.write_executable(self.bin_dir / "curl", curl)
        if include_gh:
            gh_exit = 0 if gh_mode == "ok" else 1
            gh = f'''#!/bin/sh
printf '%s\\n' "$*" >> {shlex.quote(str(self.gh_log))}
exit {gh_exit}
'''
            self.write_executable(self.bin_dir / "gh", gh)
        unshare_exit = 0 if unshare_mode == "ok" else 1
        unshare = f'''#!/bin/sh
printf '%s\\n' "$*" >> {shlex.quote(str(self.unshare_log))}
if [ {unshare_exit} -ne 0 ]; then exit {unshare_exit}; fi
shift 2
exec "$@"
'''
        self.write_executable(self.bin_dir / "unshare", unshare)

    def run_installer(self) -> subprocess.CompletedProcess[str]:
        env = {
            "HOME": str(self.home),
            "PATH": str(self.bin_dir),
            "LANG": "C.UTF-8",
        }
        return subprocess.run(
            [shutil.which("bash") or "/bin/bash", str(INSTALLER)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=90,
        )

    def assert_unchanged(
        self,
        previous: bytes,
        record: bytes,
        rollback: bytes,
        *,
        record_mode: int = 0o600,
    ) -> None:
        self.assertEqual(self.bin_path.read_bytes(), previous)
        self.assertEqual(self.record_path.read_bytes(), record)
        self.assertEqual(
            stat.S_IMODE(self.record_path.stat().st_mode), record_mode
        )
        self.assertEqual(self.rollback_path.read_bytes(), rollback)

    def assert_held_back(self, result: subprocess.CompletedProcess[str], *fragments: str) -> None:
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(self.marker_path.is_file(), "held-back marker must exist")
        self.assertEqual(stat.S_IMODE(self.marker_path.stat().st_mode), 0o600)
        marker = self.marker_path.read_text(encoding="utf-8")
        output = result.stdout + result.stderr + "\n" + marker
        for fragment in fragments:
            self.assertIn(fragment, output)


class InstallerFailureTests(InstallerTestBase):
    def test_rejected_checksum_leaves_binary_rollback_record_unchanged(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release(wrong_checksum=True)
        self.write_stubs()
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "checksum")
        self.assertFalse(
            self.gh_log.exists() and self.gh_log.read_text(encoding="utf-8").strip(),
            "attestation must not run after a rejected checksum",
        )

    def test_missing_asset_in_checksums_file_fails_closed(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release(missing_asset=True)
        self.write_stubs()
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "checksums")
        self.assertFalse(
            self.gh_log.exists() and self.gh_log.read_text(encoding="utf-8").strip()
        )

    def test_corrupted_tarball_fails_checksum(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release(corrupt_tarball=True)
        self.write_stubs()
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "checksum")

    def test_draft_prerelease_or_malformed_tag_fails_closed(self) -> None:
        for label, kwargs in (
            ("draft", {"draft": True}),
            ("prerelease", {"prerelease": True}),
            ("malformed", {"tag": "v2.4"}),
            ("not-version-shaped", {"tag": "release-2.4.1"}),
        ):
            with self.subTest(mutation=label):
                for path in (self.home / ".local",):
                    if path.exists():
                        shutil.rmtree(path)
                for log in (self.curl_log, self.gh_log, self.unshare_log):
                    if log.exists():
                        log.unlink()
                self.marker_path.unlink(missing_ok=True)
                previous = self.install_previous_binary()
                record, rollback = self.seed_state()
                self.build_release(**kwargs)  # type: ignore[arg-type]
                self.write_stubs()
                result = self.run_installer()
                self.assert_unchanged(previous, record, rollback)
                self.assertNotEqual(result.returncode, 0)
                curl_log = self.curl_log.read_text(encoding="utf-8")
                self.assertNotIn(ASSET, curl_log)
                self.assertNotIn("checksums", curl_log)

    def test_added_tool_holds_back_release_and_names_the_tool(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release(add_tool="extra_new_tool")
        self.write_stubs()
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "tool list", "extra_new_tool")

    def test_removed_tool_holds_back_release_and_names_the_tool(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release(remove_tool="get_me")
        self.write_stubs()
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "tool list", "get_me")

    def test_missing_network_isolation_fails_closed(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs(unshare_mode="fail")
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "network isolation")


class AttestationVerificationTests(InstallerTestBase):
    """Isolated attestation-check tests (kept separate from all other suites)."""

    def test_attestation_verify_receives_expected_signer_workflow_and_tag(self) -> None:
        self.install_previous_binary()
        self.seed_state()
        self.build_release()
        self.write_stubs()
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        gh_args = self.gh_log.read_text(encoding="utf-8")
        self.assertIn("attestation verify", gh_args)
        self.assertIn("github-mcp-server_Linux_x86_64.tar.gz", gh_args)
        self.assertIn("--repo github/github-mcp-server", gh_args)
        self.assertIn(
            "--signer-workflow github/github-mcp-server/.github/workflows/goreleaser.yml",
            gh_args,
        )
        self.assertIn("--source-ref refs/tags/v2.4.1", gh_args)

    def test_failed_attestation_leaves_state_unchanged(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs(gh_mode="fail")
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "attestation")

    def test_missing_gh_stops_without_checksum_only_fallback(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs(include_gh=False)
        result = self.run_installer()
        self.assert_unchanged(previous, record, rollback)
        self.assert_held_back(result, "gh", "attestation")


class InstallerSuccessTests(InstallerTestBase):
    def test_successful_install_is_atomic_with_rollback_copy_and_0600_record(self) -> None:
        previous = self.install_previous_binary()
        self.seed_state()
        release = self.build_release()
        self.write_stubs()
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        self.assertEqual(self.bin_path.read_bytes(), release["binary"])
        self.assertEqual(self.rollback_path.read_bytes(), previous)
        mode = stat.S_IMODE(self.record_path.stat().st_mode)
        self.assertEqual(mode, 0o600)
        record = json.loads(self.record_path.read_text(encoding="utf-8"))
        self.assertEqual(record["version"], "2.4.1")
        self.assertEqual(record["sha256"], release["sha256"])
        self.assertEqual(record["source_tag"], "v2.4.1")
        self.assertEqual(record["attestation"], "verified")
        self.assertEqual(record["tool_lists"], "matched")
        self.assertNotIn("token", json.dumps(record).lower())
        self.assertFalse(self.marker_path.exists())

        curl_log = self.curl_log.read_text(encoding="utf-8")
        self.assertIn(
            "https://api.github.com/repos/github/github-mcp-server/releases/latest",
            curl_log,
        )
        self.assertIn(
            "https://github.com/github/github-mcp-server/releases/download/v2.4.1/"
            + ASSET,
            curl_log,
        )
        self.assertIn(
            "https://github.com/github/github-mcp-server/releases/download/v2.4.1/"
            "github-mcp-server_2.4.1_checksums.txt",
            curl_log,
        )
        unshare_log = self.unshare_log.read_text(encoding="utf-8")
        self.assertIn("-rn -- true", unshare_log)
        self.assertIn("--toolsets=context,repos,pull_requests,issues", unshare_log)
        self.assertIn("--oauth-scopes=repo,read:org", unshare_log)
        self.assertIn("stdio", unshare_log)

    def test_equal_installed_version_is_an_idempotent_noop(self) -> None:
        previous = self.install_previous_binary("2.4.1")
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs()
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("already installed", result.stderr)
        self.assertEqual(self.bin_path.read_bytes(), previous)
        self.assertEqual(self.record_path.read_bytes(), record)
        self.assertEqual(self.rollback_path.read_bytes(), rollback)
        curl_log = self.curl_log.read_text(encoding="utf-8")
        self.assertNotIn(ASSET, curl_log)

    def test_newer_installed_version_is_never_downgraded(self) -> None:
        previous = self.install_previous_binary("9.9.9")
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs()
        result = self.run_installer()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("no downgrade", result.stderr)
        self.assertEqual(self.bin_path.read_bytes(), previous)
        self.assertEqual(self.record_path.read_bytes(), record)
        self.assertEqual(self.rollback_path.read_bytes(), rollback)
        self.assertNotIn(ASSET, self.curl_log.read_text(encoding="utf-8"))

    def test_lock_serializes_timer_and_manual_runs(self) -> None:
        previous = self.install_previous_binary()
        record, rollback = self.seed_state()
        self.build_release()
        self.write_stubs()
        lock_path = self.state_dir / "install.lock"
        with open(lock_path, "w", encoding="utf-8") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                result = self.run_installer()
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("already in progress", result.stderr)
        self.assert_unchanged(previous, record, rollback)
        self.assertFalse(self.curl_log.exists())


class NarrowInstallerAndTimerTests(unittest.TestCase):
    """#592 AC4: the installer and timer unit carry none of the forbidden actions."""

    def setUp(self) -> None:
        self.installer_text = INSTALLER.read_text(encoding="utf-8")
        self.install_sh_text = INSTALL_SH.read_text(encoding="utf-8")

    @staticmethod
    def extract_unit(text: str, begin: str) -> str:
        start = text.find(begin)
        assert start >= 0, begin
        body_start = start + len(begin)
        end = text.find("\nEOF\n", body_start)
        assert end >= 0, begin
        return text[body_start:end]

    def test_installer_has_no_secret_config_or_service_action(self) -> None:
        for forbidden in (
            ".secrets",
            "profiles.sh",
            "opencode.jsonc",
            "EnvironmentFile",
            "systemctl",
            "opencode service",
            "install.sh",
        ):
            with self.subTest(forbidden=forbidden):
                if forbidden == "install.sh":
                    # install-github-mcp.sh is allowed; bare install.sh is not.
                    self.assertNotIn("install.sh", self.installer_text)
                else:
                    self.assertNotIn(forbidden, self.installer_text)

    def test_timer_units_are_narrow_and_run_only_the_installer(self) -> None:
        service = self.extract_unit(
            self.install_sh_text, 'cat > "$TIMER_SERVICE_PATH" <<EOF\n'
        )
        timer = self.extract_unit(
            self.install_sh_text, 'cat > "$TIMER_UNIT_PATH" <<EOF\n'
        )
        executable_lines = [
            line
            for line in service.splitlines()
            if line.startswith("ExecStart=")
        ]
        self.assertEqual(len(executable_lines), 1)
        self.assertTrue(
            executable_lines[0].endswith("/install-github-mcp.sh"),
            executable_lines[0],
        )
        self.assertIn("Type=oneshot", service)
        self.assertIn("RuntimeMaxSec=", service)
        self.assertIn("NoNewPrivileges=yes", service)
        self.assertIn("OnCalendar=weekly", timer)
        self.assertIn("Persistent=true", timer)
        for unit in (service, timer):
            for forbidden in (
                "Environment",
                "secrets",
                "profiles.sh",
                "opencode.jsonc",
                "restart",
                "systemctl",
                "install.sh",
            ):
                with self.subTest(forbidden=forbidden):
                    self.assertNotIn(forbidden, unit)

    def test_install_sh_carries_no_github_mcp_version_or_checksum(self) -> None:
        self.assertNotIn("GITHUB_MCP_VERSION", self.install_sh_text)
        self.assertNotIn("GITHUB_MCP_TARBALL_SHA256", self.install_sh_text)
        self.assertIn('bash "$SCRIPT_DIR/install-github-mcp.sh"', self.install_sh_text)


if __name__ == "__main__":
    unittest.main()
