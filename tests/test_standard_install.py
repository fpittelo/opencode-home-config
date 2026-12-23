# TDD validation suite for the return to standard OpenCode launch and the
# retirement of the HOME/WORK profile separation mechanism (issue #627,
# MADR-0042).
#
# Covers AC1, AC2 and AC5:
#   - AC1: install.sh has no profiles.sh/oc-home() provisioning, no
#     OPENCODE_CONFIG/OPENCODE_CONFIG_DIR wrapper, and no oc-home final echo;
#     it removes a legacy profiles.sh and legacy rc source lines, appends the
#     canonical `[ -f <dest>/.secrets.env ] && source <dest>/.secrets.env` line
#     to both ~/.bashrc and ~/.profile idempotently, migrates the secrets file
#     per the issue's migration matrix, scrubs GITHUB_TOKEN_PROJECTS, keeps
#     umask 077 / mode 600 / chmod 700 / systemd unset+verify / legacy switcher
#     cleanup / fail-closed `.secrets*.env` assertion, uses install/rm only
#     (no mv), and never prints a secret value.
#   - AC2: opencode.jsonc literal deny globs cover `.secrets.env`
#     (`.secrets*.env`), the broad `.config/**/*.env` deny is unchanged, the
#     comment is updated, the code-reviewer example path is updated, and a
#     standard `opencode` launched from an interactive shell (with `.secrets.env`
#     sourced via rc) receives every `{env:VAR}` referenced by opencode.jsonc
#     without any OPENCODE_CONFIG/OPENCODE_CONFIG_DIR requirement.
#   - AC5: retained non-profile guards (symlinks, herdr pin, playwright
#     integrity, podman presence guard, git identity guard, weekly timer
#     units, .gitignore coverage). #635 (MADR-0043): the four-variable secrets
#     template, retired INTERVALS_API_KEY/INTERVALS_ATHLETE_ID line-wise
#     scrub, and no Coach image pre-pull (podman remains harness-only).
#
# LIVE-HOST SAFETY: every behavioral test runs install.sh against a
# SANDBOXED fake $HOME with stubbed systemctl (no systemd user session),
# podman, curl, openssl, and pinned-binary version spies — never the real
# home directory, never the real systemd user environment, never the
# network. No real secrets are used anywhere in this suite.

from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTALL_SH = REPO_ROOT / "install.sh"
OPENCODE_JSONC = REPO_ROOT / "opencode.jsonc"
CODE_REVIEWER = REPO_ROOT / "agents" / "code-reviewer.md"
GITIGNORE_PATH = REPO_ROOT / ".gitignore"

SECRETS_NAME = ".secrets.env"
LEGACY_SECRETS_NAME = ".secrets-home.env"
PROFILES_NAME = "profiles.sh"
PODMAN_LOG_NAME = "podman-calls.log"

# Tools install.sh needs on PATH before it reaches the runtime guard (#416):
# the masked run must not inherit the developer's real PATH — a podman
# installed on the host would otherwise satisfy the guard. node/npx are the
# BROWSER MCP runtime prerequisites the #435 guard checks first.
GUARD_PATH_TOOLS = (
    "bash",
    "cat",
    "chmod",
    "dirname",
    "flock",
    "grep",
    "head",
    "ln",
    "mkdir",
    "mktemp",
    "node",
    "npx",
    "python3",
    "rm",
    "sed",
    "sha256sum",
    "tar",
    "uname",
)

# Pinned-artifact values from install.sh the stubs must satisfy so the
# sandboxed runs take the "already installed / verified" skip paths instead
# of touching the network.
GITHUB_MCP_VERSION = "2.4.1"
HERDR_VERSION = "0.9.5"
HERDR_BINARY_SHA256 = (
    "14d9e8bc8b4a9e0118d77c32266f76d461f09b40342eb23752960bd89f59929d"
)
PLAYWRIGHT_MCP_VERSION = "0.0.83"
PLAYWRIGHT_MCP_DIGEST = (
    "oNcl+Ae2/IAjhfPeP46BfIkSakfmprY+aOtkv5MjrQ4lPav4/yNtPhL0iq8SlIM90oApWgBD"
    "UxaNKvktazUKOg=="
)

TEMPLATE_VARS = (
    "OPENROUTER_HOME_API_KEY",
    "EPFL_AI_API_KEY",
    "GITHUB_PERSONAL_ACCESS_TOKEN",
    "GITHUB_TOKEN_CODE_REVIEWER",
)

# The live legacy switcher block (uncommented variant, references
# /AI_OS_ROOT) — mirrors the real VIDAR .bashrc layout.
LEGACY_SWITCHER_BLOCK = """\
# ==========================================
# OPENCODE UNIFIED STORAGE & PROFILE MANAGER
# ==========================================

function opencode-switch-context() {
    local CONFIG_ROOT="/AI_OS_ROOT/CONFIGS/OPENCODE"
    local DEST="$HOME/.config/opencode"

    # Clean the old connections
    mkdir -p "$DEST"
    rm -rf "$DEST/opencode.jsonc" "$DEST/agents" "$DEST/skills"

    if [ "$1" == "home" ]; then
        ln -sf $CONFIG_ROOT/profiles/profile.vidar-home.jsonc $DEST/opencode.jsonc
        echo "🟢 Switched to HOME context"

    elif [ "$1" == "work" ]; then
        ln -sf $CONFIG_ROOT/profiles/profile.vidar-work.jsonc $DEST/opencode.jsonc
        echo "🏢 Switched to WORK context"
    fi
}

# Quick Status Checker
function opencode-status() {
    local target=$(readlink $HOME/.config/opencode/opencode.jsonc)

    if [[ "$target" == *"pro-work"* ]]; then
        echo "🏢 ACTIVE PROFILE: OFFICE WORK ($target)"
    else
        echo "⚠️  NO PROFILE LINKED"
    fi
}
"""

# Commented-out variant (defensive: also removed if encountered).
LEGACY_SWITCHER_BLOCK_COMMENTED = "\n".join(
    f"# {line}" if line.strip() else line for line in LEGACY_SWITCHER_BLOCK.splitlines()
)

LEGACY_PROFILES_SH = """\
# profiles.sh — retired per-pane profile selection snippet (issue #177).
oc-work() {
    (
        OPENCODE_CONFIG="$HOME/projects/opencode-work-config/opencode.jsonc" \\
        OPENCODE_CONFIG_DIR="$HOME/projects/opencode-work-config" \\
            exec opencode "$@"
    )
}

oc-home() {
    (
        set -a
        source "$HOME/.config/opencode/.secrets-home.env"
        set +a
        OPENCODE_CONFIG="$HOME/projects/opencode-home-config/opencode.jsonc" \\
        OPENCODE_CONFIG_DIR="$HOME/projects/opencode-home-config" \\
            exec opencode "$@"
    )
}
"""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_fake_home(tmp_path: Path) -> Path:
    """Create a sandboxed fake $HOME directory."""
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)
    return fake_home


def _dest(fake_home: Path) -> Path:
    return fake_home / ".config" / "opencode"


def _canonical_line(fake_home: Path) -> str:
    dest = _dest(fake_home)
    return f"[ -f {dest}/{SECRETS_NAME} ] && source {dest}/{SECRETS_NAME}"


def _install_stubs(
    fake_home: Path,
    *,
    mask_podman: bool = False,
    git_identity: bool = True,
    openssl_digest: str = PLAYWRIGHT_MCP_DIGEST,
) -> Path:
    """Install stub executables so install.sh never touches the network,
    the real systemd user session, or the real container runtime."""
    stub_bin = fake_home / ".stub-bin"
    stub_bin.mkdir(exist_ok=True)

    def stub(name: str, body: str) -> None:
        path = stub_bin / name
        path.write_text(body, encoding="utf-8")
        os.chmod(path, 0o755)

    stub("systemctl", "#!/bin/sh\nexit 1\n")
    if not mask_podman:
        stub(
            "podman",
            f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{fake_home / PODMAN_LOG_NAME}"\nexit 0\n',
        )
    stub(
        "curl",
        '#!/bin/sh\nout=""\nurl=""\nwhile [ $# -gt 0 ]; do\n'
        '  case "$1" in -o) out="$2"; shift 2;; *) url="$1"; shift;; esac\ndone\n'
        'case "$url" in\n'
        f'  */releases/latest) printf \'{{"tag_name":"v{GITHUB_MCP_VERSION}","draft":false,"prerelease":false}}\\n\' > "$out" ;;\n'
        '  *) : > "$out" ;;\nesac\n',
    )
    stub(
        "openssl",
        '#!/bin/sh\ncase "$*" in\n'
        f"  *base64*) cat ;;\n  *) echo '{openssl_digest}' ;;\nesac\n",
    )
    if git_identity:
        stub(
            "git",
            '#!/bin/sh\ncase "$*" in\n'
            '  "config --get user.name") echo "Sandboxed Agent" ;;\n'
            '  "config --get user.email") echo "agent@example.invalid" ;;\n'
            "  *) exit 0 ;;\nesac\n",
        )
    else:
        stub("git", "#!/bin/sh\nexit 1\n")
    # Version spies live in $HOME/.local/bin (where install.sh checks for the
    # pinned binaries), so both install blocks take their idempotent skip
    # paths and never download anything.
    local_bin = fake_home / ".local" / "bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    spy_github = local_bin / "github-mcp-server"
    spy_github.write_text(
        f"#!/bin/sh\necho 'Version: {GITHUB_MCP_VERSION}'\n", encoding="utf-8"
    )
    os.chmod(spy_github, 0o755)
    spy_herdr = local_bin / "herdr"
    spy_herdr.write_text(f"#!/bin/sh\necho 'herdr {HERDR_VERSION}'\n", encoding="utf-8")
    os.chmod(spy_herdr, 0o755)
    return stub_bin


def _guard_path(fake_home: Path, stub_bin: Path, *, mask_git: bool = False) -> Path:
    """Minimal PATH for the masked guard runs (#416 AC2/C7, #422 AC1)."""
    masked_bin = fake_home / ".masked-bin"
    masked_bin.mkdir(exist_ok=True)
    for tool in GUARD_PATH_TOOLS:
        resolved = shutil.which(tool)
        if resolved is not None:
            os.symlink(resolved, masked_bin / tool)
    for entry in stub_bin.iterdir():
        if mask_git and entry.name == "git":
            continue
        os.symlink(entry, masked_bin / entry.name)
    return masked_bin


def run_install(
    fake_home: Path,
    *,
    mask_podman: bool = False,
    git_identity: bool = True,
    mask_git: bool = False,
    openssl_digest: str = PLAYWRIGHT_MCP_DIGEST,
) -> subprocess.CompletedProcess[str]:
    """Run install.sh against a sandboxed fake $HOME (never the real one)."""
    stub_bin = _install_stubs(
        fake_home,
        mask_podman=mask_podman,
        git_identity=git_identity,
        openssl_digest=openssl_digest,
    )
    env = os.environ.copy()
    env["HOME"] = str(fake_home)
    env["PATH"] = (
        str(_guard_path(fake_home, stub_bin, mask_git=mask_git))
        if (mask_podman or mask_git)
        else f"{stub_bin}{os.pathsep}{env.get('PATH', '')}"
    )
    return subprocess.run(
        [str(INSTALL_SH)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )


def install_text() -> str:
    """Return the install.sh source text."""
    return INSTALL_SH.read_text(encoding="utf-8")


def _write_exec(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")
    os.chmod(path, 0o755)


def _referenced_env_vars() -> list[str]:
    text = OPENCODE_JSONC.read_text(encoding="utf-8")
    return sorted(set(re.findall(r"\{env:([A-Za-z_][A-Za-z0-9_]*)\}", text)))


# ---------------------------------------------------------------------------
# AC1 — standard launch, symlinks, template, no retired mechanism
# ---------------------------------------------------------------------------


class TestStandardInstallBase(unittest.TestCase):
    def test_symlinks_and_secrets_template_are_provisioned(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(
                result.returncode, 0, f"install.sh failed: {result.stderr}"
            )

            dest = _dest(fake_home)
            self.assertTrue((dest / "opencode.jsonc").is_symlink())
            self.assertEqual(
                (dest / "opencode.jsonc").resolve(), OPENCODE_JSONC.resolve()
            )
            self.assertTrue((dest / "agents").is_symlink())
            self.assertTrue((dest / "skills").is_symlink())

            secrets = dest / SECRETS_NAME
            self.assertTrue(secrets.is_file(), "secrets template must be created")
            mode = stat.S_IMODE(secrets.stat().st_mode)
            self.assertEqual(mode, 0o600, f"secrets file must be mode 600, got {oct(mode)}")
            content = secrets.read_text(encoding="utf-8")
            for var in TEMPLATE_VARS:
                self.assertIn(f'export {var}=""', content)
            for retired in ("INTERVALS_API_KEY", "INTERVALS_ATHLETE_ID"):
                self.assertNotIn(retired, content)
            self.assertTrue(content.endswith("\n"), "secrets file must end with a newline")
            self.assertFalse(
                (dest / LEGACY_SECRETS_NAME).exists(),
                "no .secrets-home.env may be created",
            )
            self.assertFalse(
                (dest / PROFILES_NAME).exists(),
                "profiles.sh must not be provisioned",
            )

    def test_install_sh_has_retired_profile_selection_mechanism(self) -> None:
        text = install_text()
        for forbidden in (
            "oc-home",
            "oc-work",
            "OPENCODE_CONFIG",
            "OPENCODE_CONFIG_DIR",
            "PROFILES_SH=",
            'cat >> "$PROFILES_SH"',
        ):
            self.assertNotIn(
                forbidden,
                text,
                f"install.sh still contains the retired mechanism: {forbidden!r}",
            )
        self.assertIn('rm -f "$DEST/profiles.sh"', text)
        self.assertRegex(
            text, r"exit\s+1", "install.sh must keep fail-closed exit behaviour"
        )

    def test_install_sh_uses_install_and_rm_only_no_mv(self) -> None:
        for line in install_text().splitlines():
            if line.lstrip().startswith("#"):
                continue
            self.assertIsNone(
                re.search(r"(^|[;&|]\s*)mv\s", line),
                f"install.sh must not use mv (use install/rm): {line!r}",
            )

    def test_install_does_not_print_profile_selection_instructions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(
                result.returncode, 0, f"install.sh failed: {result.stderr}"
            )
            combined = result.stdout + result.stderr
            self.assertIn("configured successfully", result.stdout)
            for forbidden in (
                "oc-home",
                "oc-work",
                "OPENCODE_CONFIG",
                "profiles.sh",
                "profile selection",
            ):
                self.assertNotIn(forbidden, combined)

    def test_install_sh_removes_profiles_sh_unconditionally(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            (dest / PROFILES_NAME).write_text(LEGACY_PROFILES_SH, encoding="utf-8")

            first = run_install(fake_home)
            self.assertEqual(first.returncode, 0, f"install.sh failed: {first.stderr}")
            self.assertFalse(
                (dest / PROFILES_NAME).exists(),
                "profiles.sh must be removed unconditionally (MADR-0042)",
            )

            second = run_install(fake_home)
            self.assertEqual(
                second.returncode, 0, f"install.sh re-run failed: {second.stderr}"
            )
            self.assertFalse((dest / PROFILES_NAME).exists())


# ---------------------------------------------------------------------------
# AC1 — secrets migration matrix
# ---------------------------------------------------------------------------


class TestSecretsMigrationMatrix(unittest.TestCase):
    def _assert_mode_600(self, path: Path) -> None:
        mode = stat.S_IMODE(path.stat().st_mode)
        self.assertEqual(mode, 0o600, f"{path.name} must be mode 600, got {oct(mode)}")

    def _assert_no_print(self, result: subprocess.CompletedProcess[str], *markers: str) -> None:
        combined = result.stdout + result.stderr
        for marker in markers:
            self.assertNotIn(marker, combined, "secret values must never be printed")

    def test_old_populated_new_absent_installs_as_secrets_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-migration-marker"\n'
                'export GITHUB_PERSONAL_ACCESS_TOKEN="fake-migration-gh-marker"\n',
                encoding="utf-8",
            )
            os.chmod(old, 0o644)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            new = dest / SECRETS_NAME
            self.assertTrue(new.is_file())
            self._assert_mode_600(new)
            content = new.read_text(encoding="utf-8")
            self.assertIn("fake-migration-marker", content)
            self.assertIn("fake-migration-gh-marker", content)
            self.assertTrue(content.endswith("\n"))
            self.assertFalse(old.exists(), "old .secrets-home.env must be removed")
            self._assert_no_print(
                result, "fake-migration-marker", "fake-migration-gh-marker"
            )

    def test_neither_exists_creates_the_six_variable_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            secrets = _dest(fake_home) / SECRETS_NAME
            self._assert_mode_600(secrets)
            content = secrets.read_text(encoding="utf-8")
            for var in TEMPLATE_VARS:
                self.assertIn(f'export {var}=""', content)
            self.assertTrue(content.endswith("\n"))

    def test_both_populated_keeps_new_values_and_appends_missing_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            new = dest / SECRETS_NAME
            # Deliberately no trailing newline to exercise the ensure-newline step.
            new.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-new-value"\n'
                'export EPFL_AI_API_KEY="fake-new-epfl"',
                encoding="utf-8",
            )
            os.chmod(new, 0o644)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-old-value"\n'
                'export EPFL_AI_API_KEY="fake-old-epfl"\n'
                'export GITHUB_PERSONAL_ACCESS_TOKEN="fake-old-gh"\n',
                encoding="utf-8",
            )
            os.chmod(old, 0o600)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            self._assert_mode_600(new)
            content = new.read_text(encoding="utf-8")
            self.assertIn("fake-new-value", content)
            self.assertNotIn("fake-old-value", content)
            self.assertIn("fake-new-epfl", content)
            self.assertNotIn("fake-old-epfl", content)
            self.assertIn('export GITHUB_PERSONAL_ACCESS_TOKEN="fake-old-gh"', content)
            self.assertTrue(content.endswith("\n"))
            self.assertFalse(old.exists())
            self._assert_no_print(
                result, "fake-new-value", "fake-new-epfl", "fake-old-gh"
            )

    def test_populated_old_replaces_unpopulated_new(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            new = dest / SECRETS_NAME
            new.write_text(
                'export OPENROUTER_HOME_API_KEY=""\n'
                'export EPFL_AI_API_KEY=""\n',
                encoding="utf-8",
            )
            os.chmod(new, 0o644)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-populated-old"\n',
                encoding="utf-8",
            )
            os.chmod(old, 0o600)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            self._assert_mode_600(new)
            content = new.read_text(encoding="utf-8")
            self.assertIn("fake-populated-old", content)
            self.assertNotIn('export OPENROUTER_HOME_API_KEY=""', content)
            self.assertTrue(content.endswith("\n"))
            self.assertFalse(old.exists())
            self._assert_no_print(result, "fake-populated-old")

    def test_unpopulated_old_installs_as_secrets_env_and_removes_old(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY=""\n'
                'export INTERVALS_API_KEY=""',
                encoding="utf-8",
            )
            os.chmod(old, 0o600)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            new = dest / SECRETS_NAME
            self.assertTrue(new.is_file())
            self._assert_mode_600(new)
            content = new.read_text(encoding="utf-8")
            self.assertIn('export OPENROUTER_HOME_API_KEY=""', content)
            self.assertNotIn("INTERVALS_API_KEY", content)
            self.assertTrue(content.endswith("\n"))
            self.assertFalse(old.exists())

    def test_github_token_projects_is_scrubbed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-keep-marker"\n'
                'export GITHUB_TOKEN_PROJECTS="fake-project-pat-marker"\n',
                encoding="utf-8",
            )
            os.chmod(old, 0o600)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            new = dest / SECRETS_NAME
            content = new.read_text(encoding="utf-8")
            self.assertNotIn("GITHUB_TOKEN_PROJECTS", content)
            self.assertIn("fake-keep-marker", content)
            self._assert_mode_600(new)
            self.assertTrue(content.endswith("\n"))
            self._assert_no_print(result, "fake-project-pat-marker")

    def test_intervals_api_secrets_are_scrubbed_from_populated_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            new = dest / SECRETS_NAME
            new.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-keep-marker"\n'
                'export INTERVALS_API_KEY="fake-intervals-key-marker"\n'
                'export INTERVALS_ATHLETE_ID="fake-intervals-athlete-marker"\n'
                'export GITHUB_PERSONAL_ACCESS_TOKEN="fake-gh-marker"\n',
                encoding="utf-8",
            )
            os.chmod(new, 0o600)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            content = new.read_text(encoding="utf-8")
            self.assertNotIn("INTERVALS_API_KEY", content)
            self.assertNotIn("INTERVALS_ATHLETE_ID", content)
            self.assertIn("fake-keep-marker", content)
            self.assertIn("fake-gh-marker", content)
            self._assert_mode_600(new)
            self.assertTrue(content.endswith("\n"))
            self._assert_no_print(
                result,
                "fake-intervals-key-marker",
                "fake-intervals-athlete-marker",
            )
            # Idempotent re-run: no further change, still mode 600, no print.
            second = run_install(fake_home)
            self.assertEqual(
                second.returncode, 0, f"install.sh re-run failed: {second.stderr}"
            )
            self.assertEqual(new.read_text(encoding="utf-8"), content)
            self._assert_mode_600(new)
            self._assert_no_print(
                second,
                "fake-intervals-key-marker",
                "fake-intervals-athlete-marker",
            )

    def test_intervals_api_secrets_are_scrubbed_after_migration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            old = dest / LEGACY_SECRETS_NAME
            old.write_text(
                'export OPENROUTER_HOME_API_KEY="fake-migrate-keep"\n'
                'export INTERVALS_API_KEY="fake-migrate-key-marker"\n'
                'export INTERVALS_ATHLETE_ID="fake-migrate-athlete-marker"\n',
                encoding="utf-8",
            )
            os.chmod(old, 0o644)

            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            new = dest / SECRETS_NAME
            content = new.read_text(encoding="utf-8")
            self.assertNotIn("INTERVALS_API_KEY", content)
            self.assertNotIn("INTERVALS_ATHLETE_ID", content)
            self.assertIn("fake-migrate-keep", content)
            self._assert_mode_600(new)
            self.assertTrue(content.endswith("\n"))
            self.assertFalse(old.exists())
            self._assert_no_print(
                result,
                "fake-migrate-key-marker",
                "fake-migrate-athlete-marker",
            )

    def test_secrets_are_provisioned_under_umask_077(self) -> None:
        text = install_text()
        self.assertIn("umask 077", text)
        self.assertIn(f'SECRETS_FILE="$DEST/{SECRETS_NAME}"', text)
        self.assertIn(f'OLD_SECRETS_FILE="$DEST/{LEGACY_SECRETS_NAME}"', text)

    def test_fail_closed_glob_covers_secrets_env(self) -> None:
        text = install_text()
        self.assertIn("-name '.secrets*.env'", text)
        self.assertNotIn(".secrets-*.env", text)
        self.assertIn("-perm /044", text)

    def test_readable_secrets_env_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            leaked = dest / SECRETS_NAME
            leaked.write_text(
                "OPENROUTER_HOME_API_KEY=fake-not-a-secret\n", encoding="utf-8"
            )
            os.chmod(leaked, 0o644)

            result = run_install(fake_home)
            self.assertNotEqual(
                result.returncode,
                0,
                "install.sh must fail when .secrets.env is group/world-readable",
            )
            self.assertIn("FATAL", result.stderr)


# ---------------------------------------------------------------------------
# AC1 — rc cleanup, canonical sourcing, legacy switcher, permissions, systemd
# ---------------------------------------------------------------------------


class TestRcProvisioning(unittest.TestCase):
    def test_rc_cleanup_and_canonical_line_are_idempotent_and_preserve_user_lines(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            dest = _dest(fake_home)
            dest.mkdir(parents=True)
            (dest / PROFILES_NAME).write_text(LEGACY_PROFILES_SH, encoding="utf-8")
            rc_body = (
                "export EDITOR=vim\n"
                "# keep my .secrets.env note\n"
                "echo profiles.sh\n"
                "source ~/some-other-tool.sh\n"
                "alias ll='ls -la'\n"
                "[ -f $HOME/.config/opencode/profiles.sh ] "
                "&& source $HOME/.config/opencode/profiles.sh\n"
                "[ -f $HOME/.config/opencode/.secrets.env ] "
                "&& source $HOME/.config/opencode/.secrets.env\n"
                "[ -f $HOME/.config/opencode/.secrets-home.env ] "
                "&& source $HOME/.config/opencode/.secrets-home.env\n"
            )
            for rc_name in (".bashrc", ".profile"):
                (fake_home / rc_name).write_text(rc_body, encoding="utf-8")

            first = run_install(fake_home)
            self.assertEqual(first.returncode, 0, f"install.sh failed: {first.stderr}")
            second = run_install(fake_home)
            self.assertEqual(
                second.returncode, 0, f"install.sh re-run failed: {second.stderr}"
            )

            canonical = _canonical_line(fake_home)
            for rc_name in (".bashrc", ".profile"):
                content = (fake_home / rc_name).read_text(encoding="utf-8")
                self.assertEqual(
                    content.count(canonical),
                    1,
                    f"{rc_name} must contain exactly one canonical .secrets.env "
                    "source line after two installs",
                )
                self.assertNotIn(".secrets-home.env", content)
                self.assertNotIn("opencode/profiles.sh", content)
                self.assertNotIn(
                    "[ -f $HOME/.config/opencode/.secrets.env ]", content
                )
                for preserved in (
                    "export EDITOR=vim",
                    "# keep my .secrets.env note",
                    "echo profiles.sh",
                    "source ~/some-other-tool.sh",
                    "alias ll='ls -la'",
                ):
                    self.assertIn(
                        preserved, content, f"{rc_name}: unrelated line was dropped"
                    )

    def test_missing_rc_files_are_created_with_one_canonical_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            self.assertEqual(run_install(fake_home).returncode, 0)
            self.assertEqual(run_install(fake_home).returncode, 0)
            canonical = _canonical_line(fake_home)
            for rc_name in (".bashrc", ".profile"):
                content = (fake_home / rc_name).read_text(encoding="utf-8")
                self.assertEqual(content.count(canonical), 1)

    def test_legacy_switcher_dead_code_is_removed_idempotently(self) -> None:
        for block in (LEGACY_SWITCHER_BLOCK, LEGACY_SWITCHER_BLOCK_COMMENTED):
            with tempfile.TemporaryDirectory() as tmp:
                fake_home = _make_fake_home(Path(tmp))
                _dest(fake_home).mkdir(parents=True)
                bashrc = fake_home / ".bashrc"
                bashrc.write_text(
                    f"export EDITOR=vim\n\n{block}\nexport PATH=/usr/bin:$PATH\n",
                    encoding="utf-8",
                )

                first = run_install(fake_home)
                self.assertEqual(
                    first.returncode, 0, f"install.sh failed: {first.stderr}"
                )
                content = bashrc.read_text(encoding="utf-8")
                for forbidden in (
                    "opencode-switch-context",
                    "opencode-status",
                    "AI_OS_ROOT",
                ):
                    self.assertNotIn(forbidden, content)
                self.assertIn("export EDITOR=vim", content)
                self.assertIn("export PATH=/usr/bin:$PATH", content)

                second = run_install(fake_home)
                self.assertEqual(
                    second.returncode, 0, f"install.sh re-run failed: {second.stderr}"
                )
                self.assertNotIn(
                    "AI_OS_ROOT", bashrc.read_text(encoding="utf-8")
                )

    def test_systemd_user_environment_secret_import_stays_retired(self) -> None:
        text = install_text()
        self.assertNotIn("import-environment", text)
        self.assertIn("unset-environment", text)
        self.assertIn("show-environment", text)
        for var in (
            "OPENROUTER_HOME_API_KEY",
            "EPFL_AI_API_KEY",
            "GITHUB_PERSONAL_ACCESS_TOKEN",
            "GITHUB_TOKEN_CODE_REVIEWER",
            "INTERVALS_API_KEY",
            "INTERVALS_ATHLETE_ID",
        ):
            self.assertIn(var, text)

    def test_config_dir_is_hardened_to_700(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            mode = stat.S_IMODE(_dest(fake_home).stat().st_mode)
            self.assertEqual(mode, 0o700, f"config dir must be mode 700, got {oct(mode)}")


# ---------------------------------------------------------------------------
# AC2 — standard launch with literal globs fixed
# ---------------------------------------------------------------------------


class TestStandardLaunch(unittest.TestCase):
    def test_opencode_jsonc_literal_globs_cover_secrets_env(self) -> None:
        text = OPENCODE_JSONC.read_text(encoding="utf-8")
        self.assertEqual(
            text.count('"/home/frede/.config/opencode/.secrets*.env": "deny"'),
            2,
            "read and edit must each deny the .secrets*.env literal glob",
        )
        self.assertNotIn(".secrets-*.env", text)
        self.assertEqual(
            text.count('"/home/frede/.config/**/*.env": "deny"'),
            2,
            "broad .config/**/*.env deny must remain unchanged",
        )
        self.assertNotIn(".secrets-home.env", text)
        self.assertIn(".secrets.env contents", text)

    def test_code_reviewer_example_path_is_updated(self) -> None:
        text = CODE_REVIEWER.read_text(encoding="utf-8")
        self.assertIn("/home/frede/.config/opencode/.secrets.env", text)
        self.assertNotIn(".secrets-home.env", text)

    def test_template_covers_referenced_secret_env_vars(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            content = (_dest(fake_home) / SECRETS_NAME).read_text(encoding="utf-8")
            for var in TEMPLATE_VARS:
                self.assertIn(f'export {var}=""', content)

    def test_interactive_shell_opencode_receives_every_referenced_env_var(
        self,
    ) -> None:
        referenced = _referenced_env_vars()
        self.assertTrue(referenced)
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")

            # Populate fake, non-secret values for every referenced variable
            # except HOME (which bash owns).
            secrets = _dest(fake_home) / SECRETS_NAME
            populated = [var for var in referenced if var != "HOME"]
            secrets.write_text(
                "".join(f'export {var}="fake-{var.lower()}-marker"\n' for var in populated),
                encoding="utf-8",
            )
            os.chmod(secrets, 0o600)

            stub_bin = fake_home / ".stub-bin"
            spy = stub_bin / "opencode"
            lines = ["#!/bin/bash"]
            for var in referenced:
                lines.append(
                    f'if [ -n "${{{var}:-}}" ]; then echo "{var}=SET"; '
                    f'else echo "{var}=EMPTY"; fi'
                )
            lines.append(
                'echo "OPENCODE_CONFIG=${OPENCODE_CONFIG:-UNSET}"\n'
                'echo "OPENCODE_CONFIG_DIR=${OPENCODE_CONFIG_DIR:-UNSET}"\n'
            )
            _write_exec(spy, "\n".join(lines))

            env = os.environ.copy()
            env["HOME"] = str(fake_home)
            env["PATH"] = f"{stub_bin}{os.pathsep}{env.get('PATH', '')}"
            env.pop("OPENCODE_CONFIG", None)
            env.pop("OPENCODE_CONFIG_DIR", None)
            # Interactive bash reads $HOME/.bashrc, where install.sh wired the
            # .secrets.env source line.
            run = subprocess.run(
                ["bash", "-ic", "opencode"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            self.assertEqual(
                run.returncode, 0, f"interactive shell run failed: {run.stderr}"
            )
            out_lines = set(run.stdout.splitlines())
            for var in referenced:
                self.assertIn(
                    f"{var}=SET",
                    out_lines,
                    f"standard opencode must receive {var} from .secrets.env",
                )
            self.assertIn("OPENCODE_CONFIG=UNSET", out_lines)
            self.assertIn("OPENCODE_CONFIG_DIR=UNSET", out_lines)
            combined = run.stdout + run.stderr
            for var in populated:
                self.assertNotIn(f"fake-{var.lower()}-marker", combined)


# ---------------------------------------------------------------------------
# AC5 — retained non-profile guards
# ---------------------------------------------------------------------------


class TestGitignoreCoverage(unittest.TestCase):
    def test_gitignore_covers_secrets_env(self) -> None:
        patterns = GITIGNORE_PATH.read_text(encoding="utf-8").splitlines()
        covered = any(
            pattern.strip() in (".secrets*.env", ".secrets.env", "*.env")
            for pattern in patterns
            if pattern.strip() and not pattern.strip().startswith("#")
        )
        self.assertTrue(
            covered,
            ".gitignore must cover .secrets.env via an explicit or glob pattern",
        )


class TestPinnedAssetGuards(unittest.TestCase):
    def test_herdr_pin_and_checksum_verification_are_retained(self) -> None:
        text = install_text()
        self.assertIn(f'HERDR_VERSION="{HERDR_VERSION}"', text)
        self.assertIn(f'HERDR_BINARY_SHA256="{HERDR_BINARY_SHA256}"', text)
        self.assertIn("sha256sum -c", text)
        self.assertIn("Linux/x86_64", text)

    def test_playwright_pin_and_integrity_verification_are_retained(self) -> None:
        text = install_text()
        self.assertIn(f'PLAYWRIGHT_MCP_VERSION="{PLAYWRIGHT_MCP_VERSION}"', text)
        self.assertIn(
            f'PLAYWRIGHT_MCP_INTEGRITY="sha512-{PLAYWRIGHT_MCP_DIGEST}"', text
        )
        self.assertIn("openssl dgst -sha512", text)

    def test_playwright_integrity_mismatch_aborts_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home, openssl_digest="AAAA-not-the-pin")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("differs from pinned", result.stderr)
            self.assertNotIn("configured successfully", result.stdout)


class TestContainerRuntimeGuard(unittest.TestCase):
    def test_guard_resolves_podman_specifically_and_no_coach_pull_remains(self) -> None:
        text = install_text()
        self.assertIn('CONTAINER_RUNTIME="podman"', text)
        self.assertNotEqual(text.find('command -v "$CONTAINER_RUNTIME"'), -1)
        self.assertNotIn("docker pull", text)
        self.assertNotIn('"$CONTAINER_RUNTIME" pull', text)
        self.assertNotIn("COACH_MAIN_IMAGE", text)
        self.assertNotIn("coach:latest", text)
        self.assertNotIn("Pre-pulling", text)

    def test_guard_aborts_when_podman_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home, mask_podman=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("podman not found", result.stderr)
            self.assertIn("sudo apt-get install -y podman", result.stderr)
            self.assertNotIn("Pre-pulling", result.stdout)
            self.assertNotIn("command not found", result.stderr)

    def test_install_never_invokes_podman_or_pulls_coach_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            podman_log = fake_home / PODMAN_LOG_NAME
            self.assertFalse(
                podman_log.exists() and podman_log.read_text(encoding="utf-8").strip(),
                "install.sh must not invoke podman (presence guard only; #635)",
            )
            self.assertNotIn("Coach image pre-pulled", result.stdout)


class TestGitIdentityGuard(unittest.TestCase):
    def test_guard_verifies_identity_without_ever_writing_one(self) -> None:
        text = install_text()
        self.assertIn("command -v git", text)
        self.assertIn("git config --get user.name", text)
        self.assertIn("git config --get user.email", text)
        for line in text.splitlines():
            stripped = line.strip()
            if "git config" not in stripped or stripped.startswith("#"):
                continue
            self.assertTrue(
                "--get" in stripped or stripped.startswith("echo"),
                f"install.sh must never write a git identity: {stripped}",
            )

    def test_aborts_with_remediation_when_identity_is_unset(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home, git_identity=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("empty ident", result.stderr)
            self.assertIn("git config --global user.name", result.stderr)
            self.assertIn("git config --global user.email", result.stderr)
            self.assertNotIn("configured successfully", result.stdout)

    def test_aborts_with_remediation_when_git_is_absent(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home, mask_git=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("git not found", result.stderr)
            self.assertIn("apt-get install -y git", result.stderr)


class TestTimerInstallation(unittest.TestCase):
    def test_install_sh_installs_narrow_weekly_user_timer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = _make_fake_home(Path(tmp))
            result = run_install(fake_home)
            self.assertEqual(result.returncode, 0, f"install.sh failed: {result.stderr}")
            unit_dir = fake_home / ".config" / "systemd" / "user"
            service = unit_dir / "opencode-github-mcp-installer.service"
            timer = unit_dir / "opencode-github-mcp-installer.timer"
            self.assertTrue(service.is_file())
            self.assertTrue(timer.is_file())
            service_text = service.read_text(encoding="utf-8")
            timer_text = timer.read_text(encoding="utf-8")
            exec_lines = [
                line
                for line in service_text.splitlines()
                if line.startswith("ExecStart=")
            ]
            self.assertEqual(len(exec_lines), 1)
            self.assertTrue(exec_lines[0].endswith("/install-github-mcp.sh"))
            self.assertIn("OnCalendar=weekly", timer_text)
            self.assertIn("Persistent=true", timer_text)
            for text in (service_text, timer_text):
                for forbidden in (
                    "Environment",
                    "secrets",
                    "profiles.sh",
                    "opencode.jsonc",
                    "restart",
                    "systemctl",
                    "install.sh",
                ):
                    self.assertNotIn(forbidden, text)


if __name__ == "__main__":
    unittest.main()
