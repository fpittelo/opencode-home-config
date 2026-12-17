#!/usr/bin/env python3
"""Regression suite for check_google_workspace_contract.py (#539 AC2).

stdlib unittest only: no pytest, no third-party imports. Each case writes a
throwaway repository tree (tempfile) and runs the checker as a subprocess, so
exit codes and failure context are covered end to end.

The checker pins the GOOGLE_WORKSPACE server contract of opencode.jsonc:

- the exact upstream reference (tag + multi-arch index digest),
- the ONE-string ``/bin/sh -c`` launch payload (including the multi-value
  ``--tools`` / ``--disabled-tools`` order) and the seven-tool selection,
- the Podman hardening flags, the keep-id mapping, the single loopback port
  publication and the two-mount credential boundary,
- the environment allow set (fixed values, one interpolated client ID) and the
  deny set (no client secret, no ``WORKSPACE_MCP_LOG_DIR``, no OTel export, no
  stateless mode),
- the root ``read``/``edit``/``bash`` credential denies (client JSON and token
  directory), ordered after the ``~/.config/opencode`` allow.

Every negative case mutates exactly one load-bearing value and must fail, so
a silently weakened contract cannot pass. A final positive control runs the
checker against THIS repository: the real configuration must satisfy it.

Run:
    python3 harness/config-validation/test_check_google_workspace_contract.py
"""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "check_google_workspace_contract.py"
REPO_ROOT = Path(__file__).resolve().parents[2]

IMAGE_REF = (
    "ghcr.io/taylorwilsdon/google_workspace_mcp:2.10.2"
    "@sha256:e245aad8ef09e3408eec2e81e81ebbbfecb276edce4bfa49d473b7a6a382ca6f"
)
LAUNCH = (
    "exec /app/.venv/bin/python main.py --transport stdio --single-user "
    "--read-only --tool-tier core --tools gmail calendar drive "
    "--disabled-tools get_drive_file_download_url get_drive_shareable_link"
)
CRED_DIR = "{env:HOME}/.config/opencode/google-workspace-mcp"
CRED_PATH = "/home/frede/.config/opencode/google-workspace-mcp"


def canonical_command() -> list[str]:
    """The exact production command array of the MCP server."""
    return [
        "podman",
        "run",
        "-i",
        "--rm",
        "--pull=missing",
        "--read-only",
        "--userns=keep-id",
        "--cap-drop=ALL",
        "--security-opt",
        "no-new-privileges",
        "--memory=512m",
        "--cpus=2",
        "--pids-limit=128",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=64m",
        "-p",
        "127.0.0.1:8765:8765",
        "-v",
        f"{CRED_DIR}/client_secret.json:/run/secrets/google-oauth-client.json:ro",
        "-v",
        f"{CRED_DIR}/credentials:/app/store_creds:rw",
        "-e",
        "GOOGLE_OAUTH_CLIENT_ID",
        "-e",
        "WORKSPACE_MCP_PORT=8765",
        "-e",
        "WORKSPACE_MCP_PORT_FALLBACK_COUNT=0",
        "-e",
        "WORKSPACE_MCP_BASE_URI=http://0.0.0.0",
        "-e",
        "GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8765/oauth2callback",
        "-e",
        "OAUTHLIB_INSECURE_TRANSPORT=1",
        "-e",
        "WORKSPACE_MCP_CREDENTIALS_DIR=/app/store_creds",
        "-e",
        "GOOGLE_CLIENT_SECRET_PATH=/run/secrets/google-oauth-client.json",
        "-e",
        "WORKSPACE_MCP_DISABLE_LOCAL_FILES=true",
        "-e",
        "WORKSPACE_MCP_MAX_FILE_BYTES=10485760",
        "-e",
        "WORKSPACE_MCP_MAX_OFFICE_XML_BYTES=10485760",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "WORKSPACE_MCP_LOG_LEVEL=INFO",
        IMAGE_REF,
        LAUNCH,
    ]


def canonical_config() -> dict[str, object]:
    """Minimal valid repository configuration (server + credential denies)."""
    return {
        "permission": {
            "GOOGLE_WORKSPACE_*": "deny",
            "read": {
                "/home/frede/.config/**": "deny",
                "/home/frede/.config/opencode/**": "allow",
                f"{CRED_PATH}/**": "deny",
            },
            "edit": {
                "/home/frede/.config/opencode/**": "allow",
                f"{CRED_PATH}/**": "deny",
            },
            "bash": {"*": "allow", "*/.config/opencode*": "deny"},
        },
        "mcp": {
            "GOOGLE_WORKSPACE": {
                "type": "local",
                "command": canonical_command(),
                "environment": {
                    "GOOGLE_OAUTH_CLIENT_ID": "{env:GOOGLE_OAUTH_CLIENT_ID}"
                },
                "enabled": True,
            }
        },
    }


def build_repo(config: dict[str, object]) -> Path:
    root = Path(tempfile.mkdtemp())
    (root / "opencode.jsonc").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8"
    )
    return root


def run_checker(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(root)],
        capture_output=True,
        text=True,
        check=False,
    )


class ContractGateTestCase(unittest.TestCase):
    def assert_gate_fails(
        self, config: dict[str, object], *fragments: str
    ) -> None:
        proc = run_checker(build_repo(config))
        output = proc.stdout + proc.stderr
        self.assertEqual(
            proc.returncode, 1, f"expected exit 1, got {proc.returncode}:\n{output}"
        )
        for fragment in fragments:
            self.assertIn(fragment, output)

    def assert_gate_passes(self, config: dict[str, object]) -> None:
        proc = run_checker(build_repo(config))
        self.assertEqual(
            proc.returncode,
            0,
            f"expected exit 0, got {proc.returncode}:\n{proc.stdout}{proc.stderr}",
        )


class UpstreamIdentityTests(ContractGateTestCase):
    def test_canonical_config_passes(self) -> None:
        self.assert_gate_passes(canonical_config())

    def test_floating_tag_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(IMAGE_REF)] = (
            "ghcr.io/taylorwilsdon/google_workspace_mcp:latest"
        )
        self.assert_gate_fails(config, "image reference")

    def test_digest_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(IMAGE_REF)] = IMAGE_REF[:-1] + "0"
        self.assert_gate_fails(config, "image reference")

    def test_fork_or_local_image_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(IMAGE_REF)] = "localhost/google_workspace_mcp:2.10.2"
        self.assert_gate_fails(config, "image reference")

    def test_docker_runtime_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[0] = "docker"
        self.assert_gate_fails(config, "podman")

    def test_missing_pull_missing_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.remove("--pull=missing")
        self.assert_gate_fails(config, "--pull=missing")


class LaunchContractTests(ContractGateTestCase):
    def test_split_launch_flags_fail(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.remove(LAUNCH)
        command += LAUNCH.split(" ")
        self.assert_gate_fails(config, "launch payload")

    def test_missing_exec_prefix_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(LAUNCH)] = LAUNCH[len("exec ") :]
        self.assert_gate_fails(config, "launch payload")

    def test_tool_order_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(LAUNCH)] = LAUNCH.replace(
            "--tools gmail calendar drive", "--tools calendar gmail drive"
        )
        self.assert_gate_fails(config, "launch payload")

    def test_disabled_tool_order_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(LAUNCH)] = LAUNCH.replace(
            "--disabled-tools get_drive_file_download_url get_drive_shareable_link",
            "--disabled-tools get_drive_shareable_link get_drive_file_download_url",
        )
        self.assert_gate_fails(config, "launch payload")

    def test_extra_service_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(LAUNCH)] = LAUNCH.replace(
            "--tools gmail calendar drive", "--tools gmail calendar drive docs"
        )
        self.assert_gate_fails(config, "launch payload")

    def test_extra_trailing_argument_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.append("--verbose")
        self.assert_gate_fails(config, "launch payload")

    def test_extra_launch_payload_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.append(LAUNCH)
        self.assert_gate_fails(config, "launch payload")


class HardeningTests(ContractGateTestCase):
    def test_missing_read_only_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.remove("--read-only")
        self.assert_gate_fails(config, "--read-only")

    def test_missing_cap_drop_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.remove("--cap-drop=ALL")
        self.assert_gate_fails(config, "--cap-drop=ALL")

    def test_missing_no_new_privileges_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        index = command.index("no-new-privileges")
        del command[index - 1 : index + 1]
        self.assert_gate_fails(config, "no-new-privileges")

    def test_missing_userns_keep_id_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.remove("--userns=keep-id")
        self.assert_gate_fails(config, "keep-id")

    def test_memory_bound_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("--memory=512m")] = "--memory=2g"
        self.assert_gate_fails(config, "--memory=512m")

    def test_cpu_bound_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("--cpus=2")] = "--cpus=4"
        self.assert_gate_fails(config, "--cpus=2")

    def test_pids_limit_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("--pids-limit=128")] = "--pids-limit=512"
        self.assert_gate_fails(config, "--pids-limit=128")

    def test_tmpfs_without_noexec_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("/tmp:rw,noexec,nosuid,nodev,size=64m")] = (
            "/tmp:rw,nosuid,size=64m"
        )
        self.assert_gate_fails(config, "tmpfs")

    def test_privileged_escape_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.append("--privileged")
        self.assert_gate_fails(config, "launch payload")


class PortContractTests(ContractGateTestCase):
    def test_wildcard_publication_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("127.0.0.1:8765:8765")] = "0.0.0.0:8765:8765"
        self.assert_gate_fails(config, "port")

    def test_foreign_port_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("127.0.0.1:8765:8765")] = "127.0.0.1:8765:9999"
        self.assert_gate_fails(config, "port")

    def test_extra_publication_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        index = command.index("127.0.0.1:8765:8765")
        command[index + 1 : index + 1] = ["-p", "127.0.0.1:8766:8766"]
        self.assert_gate_fails(config, "port")

    def test_port_env_mismatch_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("WORKSPACE_MCP_PORT=8765")] = "WORKSPACE_MCP_PORT=8766"
        self.assert_gate_fails(config, "WORKSPACE_MCP_PORT")

    def test_redirect_port_mismatch_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[
            command.index("GOOGLE_OAUTH_REDIRECT_URI=http://localhost:8765/oauth2callback")
        ] = "GOOGLE_OAUTH_REDIRECT_URI=http://localhost:9999/oauth2callback"
        self.assert_gate_fails(config, "redirect")

    def test_fallback_count_nonzero_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("WORKSPACE_MCP_PORT_FALLBACK_COUNT=0")] = (
            "WORKSPACE_MCP_PORT_FALLBACK_COUNT=3"
        )
        self.assert_gate_fails(config, "FALLBACK_COUNT")


class MountContractTests(ContractGateTestCase):
    def test_extra_home_mount_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = ["-v", "/home/frede:/host:rw"]
        self.assert_gate_fails(config, "mount")

    def test_client_secret_read_write_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        index = command.index(
            f"{CRED_DIR}/client_secret.json:/run/secrets/google-oauth-client.json:ro"
        )
        command[index] = (
            f"{CRED_DIR}/client_secret.json:/run/secrets/google-oauth-client.json:rw"
        )
        self.assert_gate_fails(config, "mount")

    def test_token_directory_read_only_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index(f"{CRED_DIR}/credentials:/app/store_creds:rw")] = (
            f"{CRED_DIR}/credentials:/app/store_creds:ro"
        )
        self.assert_gate_fails(config, "mount")

    def test_volume_long_form_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = [
            "--volume",
            f"{CRED_DIR}/credentials:/app/store_creds:rw",
        ]
        self.assert_gate_fails(config, "mount")

    def test_namespace_container_mount_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command.append("--network=host")
        self.assert_gate_fails(config, "launch payload")


class EnvironmentContractTests(ContractGateTestCase):
    def test_client_secret_env_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = ["-e", "GOOGLE_OAUTH_CLIENT_SECRET=leaked"]
        self.assert_gate_fails(config, "client secret")

    def test_client_secret_environment_map_fails(self) -> None:
        config = canonical_config()
        config["mcp"]["GOOGLE_WORKSPACE"]["environment"][  # type: ignore[index]
            "GOOGLE_OAUTH_CLIENT_SECRET"
        ] = "{env:GOOGLE_OAUTH_CLIENT_SECRET}"
        self.assert_gate_fails(config, "client secret")

    def test_log_dir_env_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = ["-e", "WORKSPACE_MCP_LOG_DIR=/tmp/logs"]
        self.assert_gate_fails(config, "WORKSPACE_MCP_LOG_DIR")

    def test_otel_export_env_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = ["-e", "OTEL_EXPORTER_OTLP_ENDPOINT=http://collector"]
        self.assert_gate_fails(config, "OTel")

    def test_stateless_env_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        image = command.index(IMAGE_REF)
        command[image:image] = ["-e", "WORKSPACE_MCP_STATELESS=true"]
        self.assert_gate_fails(config, "stateless")

    def test_unknown_environment_entry_fails(self) -> None:
        config = canonical_config()
        config["mcp"]["GOOGLE_WORKSPACE"]["environment"][  # type: ignore[index]
            "GOOGLE_OAUTH_CLIENT_SECRETS"
        ] = "/run/secrets/legacy.json"
        self.assert_gate_fails(config, "environment")

    def test_file_bound_mutation_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("WORKSPACE_MCP_MAX_FILE_BYTES=10485760")] = (
            "WORKSPACE_MCP_MAX_FILE_BYTES=104857600"
        )
        self.assert_gate_fails(config, "MAX_FILE_BYTES")

    def test_local_files_enabled_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[command.index("WORKSPACE_MCP_DISABLE_LOCAL_FILES=true")] = (
            "WORKSPACE_MCP_DISABLE_LOCAL_FILES=false"
        )
        self.assert_gate_fails(config, "DISABLE_LOCAL_FILES")

    def test_missing_credentials_dir_env_fails(self) -> None:
        config = canonical_config()
        command = config["mcp"]["GOOGLE_WORKSPACE"]["command"]  # type: ignore[index]
        command[
            command.index("WORKSPACE_MCP_CREDENTIALS_DIR=/app/store_creds")
        ] = "WORKSPACE_MCP_CREDENTIALS_DIR=/home/app/.google_workspace_mcp/credentials"
        self.assert_gate_fails(config, "CREDENTIALS_DIR")

    def test_bare_env_without_interpolation_fails(self) -> None:
        config = canonical_config()
        config["mcp"]["GOOGLE_WORKSPACE"]["environment"] = {}  # type: ignore[index]
        self.assert_gate_fails(config, "GOOGLE_OAUTH_CLIENT_ID")


class CredentialDenyTests(ContractGateTestCase):
    def test_missing_read_deny_fails(self) -> None:
        config = canonical_config()
        del config["permission"]["read"][f"{CRED_PATH}/**"]  # type: ignore[index]
        self.assert_gate_fails(config, "read")

    def test_missing_edit_deny_fails(self) -> None:
        config = canonical_config()
        del config["permission"]["edit"][f"{CRED_PATH}/**"]  # type: ignore[index]
        self.assert_gate_fails(config, "edit")

    def test_deny_before_allow_fails(self) -> None:
        config = canonical_config()
        read = config["permission"]["read"]  # type: ignore[index]
        reordered = {}
        reordered[f"{CRED_PATH}/**"] = "deny"
        reordered.update(read)
        config["permission"]["read"] = reordered
        self.assert_gate_fails(config, "order")

    def test_missing_bash_path_deny_fails(self) -> None:
        config = canonical_config()
        del config["permission"]["bash"]["*/.config/opencode*"]  # type: ignore[index]
        self.assert_gate_fails(config, "bash")

    def test_missing_server_fails(self) -> None:
        config = canonical_config()
        del config["mcp"]["GOOGLE_WORKSPACE"]
        self.assert_gate_fails(config, "GOOGLE_WORKSPACE")

    def test_invalid_jsonc_fails(self) -> None:
        root = Path(tempfile.mkdtemp())
        (root / "opencode.jsonc").write_text("{ not json", encoding="utf-8")
        proc = run_checker(root)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)


class RealRepositoryControlTest(unittest.TestCase):
    def test_real_configuration_satisfies_the_contract(self) -> None:
        proc = run_checker(REPO_ROOT)
        self.assertEqual(
            proc.returncode,
            0,
            "the real opencode.jsonc must satisfy the GOOGLE_WORKSPACE "
            f"contract:\n{proc.stdout}{proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
