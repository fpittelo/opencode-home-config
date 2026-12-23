# TDD validation suite for freshen.sh — the one-command Linux/WSL config
# freshen wrapper (#638).
#
# Covers AC1 and AC2 behaviorally and AC3 wiring via the Tier B registration:
#   - AC1: freshen.sh exists at repo root, is executable, starts with
#     `#!/usr/bin/env bash` + `set -euo pipefail`, resolves its repo root from
#     ${BASH_SOURCE[0]} + `pwd -P` (works from any cwd), runs
#     `git pull --ff-only origin main`, then runs `./install.sh` from the repo
#     root and propagates its exit code; a second clean run exits 0.
#   - AC2: fail-closed prechecks with remediation messages and non-zero exits
#     (git present, on main, detached HEAD refused, clean tree incl. untracked,
#     no merge/rebase/cherry-pick in progress); a failing --ff-only pull exits
#     non-zero, never runs install.sh, and never invokes reset/rebase/stash;
#     freshen.sh never reads or writes .secrets.env or shell rc files.
#
# LIVE-HOST SAFETY: every behavioral test runs a copy of freshen.sh inside a
# temporary sandbox with stubbed git and stubbed install.sh, a masked PATH
# (never the real git), and a sandboxed fake $HOME — never the real home
# directory, never the network.

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
FRESHEN_SH = REPO_ROOT / "freshen.sh"

GIT_STUB = """\
#!/bin/sh
if [ -n "${FAKE_GIT_LOG:-}" ]; then
  printf '%s\\n' "$*" >> "$FAKE_GIT_LOG"
fi
case "$1" in
  symbolic-ref)
    if [ -n "${FAKE_GIT_BRANCH:-}" ]; then
      printf '%s\\n' "$FAKE_GIT_BRANCH"
      exit 0
    fi
    exit 1
    ;;
  status)
    if [ -n "${FAKE_GIT_STATUS:-}" ]; then
      printf '%s\\n' "$FAKE_GIT_STATUS"
    fi
    exit 0
    ;;
  rev-parse)
    if [ "$2" = "--git-path" ]; then
      printf '%s\\n' ".git/$3"
    fi
    exit 0
    ;;
  pull)
    if [ "${FAKE_GIT_PULL_RC:-0}" != "0" ]; then
      echo "fatal: Not possible to fast-forward, aborting." >&2
      exit "$FAKE_GIT_PULL_RC"
    fi
    echo "Already up to date."
    exit 0
    ;;
  *)
    exit 0
    ;;
esac
"""

INSTALL_STUB = """\
#!/bin/sh
if [ -n "${FAKE_INSTALL_LOG:-}" ]; then
  printf 'cwd=%s args=%s\\n' "$(pwd -P)" "$*" >> "$FAKE_INSTALL_LOG"
fi
exit "${FAKE_INSTALL_RC:-0}"
"""


class FreshenSandbox:
    """Sandboxed fake repo with stubbed git + install.sh and fake $HOME."""

    def __init__(
        self,
        tmp_path: Path,
        *,
        branch: str | None = "main",
        status: str = "",
        pull_rc: int = 0,
        install_rc: int = 0,
        with_git: bool = True,
        markers: tuple[str, ...] = (),
    ) -> None:
        self.home = tmp_path / "home"
        self.home.mkdir(parents=True)
        self.repo = tmp_path / "repo"
        self.repo.mkdir()
        shutil.copy2(FRESHEN_SH, self.repo / "freshen.sh")
        (self.repo / ".git").mkdir()
        for marker in markers:
            marker_path = self.repo / ".git" / marker
            if marker.startswith("rebase-"):
                marker_path.mkdir()
            else:
                marker_path.write_text("marker\n", encoding="utf-8")

        self.git_log = tmp_path / "git.log"
        self.install_log = tmp_path / "install.log"

        stub_bin = tmp_path / "stub-bin"
        stub_bin.mkdir()
        self._write_exec(stub_bin / "git", GIT_STUB)
        self._write_exec(self.repo / "install.sh", INSTALL_STUB)

        self.masked_bin = tmp_path / "masked-bin"
        self.masked_bin.mkdir()
        for tool in ("bash", "dirname"):
            resolved = shutil.which(tool)
            if resolved is not None:
                os.symlink(resolved, self.masked_bin / tool)
        if with_git:
            os.symlink(stub_bin / "git", self.masked_bin / "git")

        self.env = {
            "HOME": str(self.home),
            "PATH": str(self.masked_bin),
            "FAKE_GIT_LOG": str(self.git_log),
            "FAKE_INSTALL_LOG": str(self.install_log),
            "FAKE_GIT_BRANCH": branch or "",
            "FAKE_GIT_STATUS": status,
            "FAKE_GIT_PULL_RC": str(pull_rc),
            "FAKE_INSTALL_RC": str(install_rc),
        }

    @staticmethod
    def _write_exec(path: Path, body: str) -> None:
        path.write_text(body, encoding="utf-8")
        os.chmod(path, 0o755)

    def run(self, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        bash = shutil.which("bash") or "bash"
        return subprocess.run(
            [bash, str(self.repo / "freshen.sh")],
            cwd=str(cwd or self.home),
            env=dict(self.env),
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    def git_lines(self) -> list[str]:
        if not self.git_log.exists():
            return []
        return self.git_log.read_text(encoding="utf-8").splitlines()

    def install_lines(self) -> list[str]:
        if not self.install_log.exists():
            return []
        return self.install_log.read_text(encoding="utf-8").splitlines()

    def pull_calls(self) -> list[str]:
        return [line for line in self.git_lines() if line.startswith("pull ")]


class TestFreshenStaticInvariants(unittest.TestCase):
    def test_script_header_executable_and_repo_resolution(self) -> None:
        self.assertTrue(FRESHEN_SH.is_file(), "freshen.sh must exist at repo root")
        self.assertTrue(
            os.access(FRESHEN_SH, os.X_OK), "freshen.sh must be executable"
        )
        text = FRESHEN_SH.read_text(encoding="utf-8")
        self.assertEqual(text.splitlines()[0], "#!/usr/bin/env bash")
        self.assertIn("set -euo pipefail", text)
        self.assertIn('${BASH_SOURCE[0]}', text)
        self.assertIn("pwd -P", text)

    def test_script_has_no_recovery_mutations_or_secret_rc_touches(self) -> None:
        text = FRESHEN_SH.read_text(encoding="utf-8")
        self.assertIsNone(
            re.search(r"\bgit\s+(reset|rebase|stash)\b", text),
            "freshen.sh must never call git reset, rebase or stash",
        )
        for forbidden in (".secrets.env", ".bashrc", ".profile"):
            self.assertNotIn(forbidden, text)


class TestFreshenHappyPath(unittest.TestCase):
    def test_happy_path_pulls_main_then_installs_from_repo_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp))
            result = sandbox.run(cwd=Path(tmp))
            self.assertEqual(
                result.returncode, 0, f"freshen.sh failed: {result.stderr}"
            )
            self.assertEqual(
                sandbox.pull_calls(), ["pull --ff-only origin main"]
            )
            self.assertEqual(
                sandbox.install_lines(),
                [f"cwd={sandbox.repo.resolve()} args="],
            )

    def test_idempotent_second_run_exits_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp))
            first = sandbox.run()
            second = sandbox.run()
            self.assertEqual(first.returncode, 0, f"first run: {first.stderr}")
            self.assertEqual(second.returncode, 0, f"second run: {second.stderr}")
            self.assertEqual(len(sandbox.pull_calls()), 2)
            self.assertEqual(
                len(sandbox.install_lines()),
                2,
                "the idempotent installer must run on every freshen",
            )


class TestFreshenPrechecks(unittest.TestCase):
    def _assert_precheck_refused(
        self,
        sandbox: FreshenSandbox,
        result: subprocess.CompletedProcess[str],
        *message_fragments: str,
    ) -> None:
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sandbox.pull_calls(), [], "pull must not run")
        self.assertEqual(sandbox.install_lines(), [], "install must not run")
        for fragment in message_fragments:
            self.assertIn(fragment.lower(), result.stderr.lower())

    def test_dirty_tracked_tree_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), status=" M README.md")
            result = sandbox.run()
            self._assert_precheck_refused(sandbox, result, "clean")

    def test_dirty_untracked_tree_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), status="?? scratch.txt")
            result = sandbox.run()
            self._assert_precheck_refused(sandbox, result, "clean")

    def test_non_main_branch_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), branch="feature/other")
            result = sandbox.run()
            self._assert_precheck_refused(sandbox, result, "main", "checkout main")

    def test_detached_head_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), branch=None)
            result = sandbox.run()
            self._assert_precheck_refused(sandbox, result, "detached")

    def test_in_progress_merge_rebase_or_cherry_pick_is_refused(self) -> None:
        for marker in (
            "MERGE_HEAD",
            "REBASE_HEAD",
            "rebase-merge",
            "rebase-apply",
            "CHERRY_PICK_HEAD",
        ):
            with self.subTest(marker=marker), tempfile.TemporaryDirectory() as tmp:
                sandbox = FreshenSandbox(Path(tmp), markers=(marker,))
                result = sandbox.run()
                self._assert_precheck_refused(sandbox, result, marker)

    def test_missing_git_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), with_git=False)
            result = sandbox.run()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("git", result.stderr.lower())
            self.assertIn("apt-get install", result.stderr)
            self.assertEqual(sandbox.install_lines(), [])


class TestFreshenFailures(unittest.TestCase):
    def test_ff_only_pull_failure_refuses_without_recovery_or_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), pull_rc=1)
            result = sandbox.run()
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(
                "Not possible to fast-forward", result.stderr, "git's message must surface"
            )
            self.assertEqual(
                sandbox.pull_calls(), ["pull --ff-only origin main"]
            )
            self.assertEqual(
                sandbox.install_lines(), [], "install must not run after pull failure"
            )
            subcommands = {line.split()[0] for line in sandbox.git_lines()}
            self.assertFalse(
                subcommands & {"reset", "rebase", "stash"},
                f"no recovery mutation allowed, saw: {sorted(subcommands)}",
            )

    def test_install_exit_code_is_propagated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp), install_rc=42)
            result = sandbox.run()
            self.assertEqual(
                result.returncode, 42, "freshen.sh must propagate install.sh's exit code"
            )
            self.assertEqual(
                sandbox.pull_calls(), ["pull --ff-only origin main"]
            )
            self.assertEqual(len(sandbox.install_lines()), 1)

    def test_no_write_to_secrets_env_or_rc_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = FreshenSandbox(Path(tmp))
            config_dir = sandbox.home / ".config" / "opencode"
            config_dir.mkdir(parents=True)
            secrets = config_dir / ".secrets.env"
            bashrc = sandbox.home / ".bashrc"
            profile = sandbox.home / ".profile"
            secrets.write_text('export OPENROUTER_HOME_API_KEY=""\n', encoding="utf-8")
            bashrc.write_text("# rc\n", encoding="utf-8")
            profile.write_text("# profile\n", encoding="utf-8")
            targets = (secrets, bashrc, profile)
            before = {
                path: (path.read_bytes(), path.stat().st_mtime_ns) for path in targets
            }
            before_tree = sorted(
                str(p.relative_to(sandbox.home))
                for p in sandbox.home.rglob("*")
            )

            result = sandbox.run()
            self.assertEqual(
                result.returncode, 0, f"freshen.sh failed: {result.stderr}"
            )

            for path in targets:
                self.assertEqual(
                    (path.read_bytes(), path.stat().st_mtime_ns),
                    before[path],
                    f"freshen.sh must not write {path.name}",
                )
            after_tree = sorted(
                str(p.relative_to(sandbox.home))
                for p in sandbox.home.rglob("*")
            )
            self.assertEqual(before_tree, after_tree)


if __name__ == "__main__":
    unittest.main()
