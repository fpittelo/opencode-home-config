#!/usr/bin/env bash
# install-github-mcp.sh — narrow installer for github-mcp-server (#592, MADR-0038).
#
# Resolves the latest published production release of github/github-mcp-server,
# verifies the Linux x86_64 tarball against the release checksums file AND its
# GitHub build attestation (expected signer workflow and release tag), checks
# the advertised tool lists of the three configured server commands against
# the committed inventory in an isolated sandbox, then activates the new binary
# atomically with a one-step rollback copy and a local record (mode 0600).
#
# No credential is read or written, no profile or config file is modified and
# no background service is touched. Called by the repository bootstrap and by
# the weekly systemd user timer.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
UPSTREAM_REPO="github/github-mcp-server"
SIGNER_WORKFLOW="github/github-mcp-server/.github/workflows/goreleaser.yml"
ARTIFACT="github-mcp-server_Linux_x86_64.tar.gz"

BIN_DIR="$HOME/.local/bin"
BIN_PATH="$BIN_DIR/github-mcp-server"
STATE_DIR="${XDG_STATE_HOME:-$HOME/.local/state}/opencode-home"
RECORD_PATH="$STATE_DIR/github-mcp-installed.json"
ROLLBACK_PATH="$STATE_DIR/github-mcp-server.rollback"
MARKER_PATH="$STATE_DIR/github-mcp-held-back"
LOCK_PATH="$STATE_DIR/install.lock"
INVENTORY_PATH="$SCRIPT_DIR/harness/config-validation/reviewer-tool-inventory.json"
SERVERS_FIXTURE="$SCRIPT_DIR/harness/config-validation/github-mcp-servers.json"

log() { printf 'install-github-mcp: %s\n' "$*" >&2; }

write_marker() {
    local summary="$1"
    local tmp="${MARKER_PATH}.tmp"
    printf 'held back github-mcp-server %s: %s\n' "${RELEASE_VERSION:-unknown}" "$summary" > "$tmp"
    chmod 600 "$tmp"
    mv -f "$tmp" "$MARKER_PATH"
}

# Build-attestation verification is isolated in this one function so the
# Product Owner decision on the attestation check (#592) can keep, drop or
# conditionally apply it with a small change; it is called after the checksum
# check and before extraction.
verify_build_attestation() {
    local tarball="$1"
    if ! command -v gh >/dev/null 2>&1; then
        log "gh not found — cannot verify the build attestation; keeping previous binary"
        write_marker "gh not found — build attestation could not be verified"
        exit 1
    fi
    log "verifying the build attestation of $ARTIFACT"
    if ! gh attestation verify "$tarball" \
        --repo "$UPSTREAM_REPO" \
        --signer-workflow "$SIGNER_WORKFLOW" \
        --source-ref "refs/tags/v${RELEASE_VERSION}"; then
        log "build attestation verification failed or unavailable; keeping previous binary"
        write_marker "build attestation verification failed or unavailable"
        exit 1
    fi
}

# Platform guard: the release artifact is Linux x86_64 only (VIDAR target).
if [ "$(uname -s)/$(uname -m)" != "Linux/x86_64" ]; then
    log "unsupported platform $(uname -s)/$(uname -m) — $ARTIFACT requires Linux x86_64"
    exit 1
fi

mkdir -p "$BIN_DIR" "$STATE_DIR"
chmod 700 "$STATE_DIR"

# Fail-closed prerequisites used by this installer.
if ! command -v flock >/dev/null 2>&1; then
    log "flock not found — cannot serialize installer runs"
    exit 1
fi
if ! command -v python3 >/dev/null 2>&1; then
    log "python3 not found — required to parse release metadata and tool lists"
    exit 1
fi
if ! command -v curl >/dev/null 2>&1; then
    log "curl not found — required to download the release"
    exit 1
fi
if ! command -v sha256sum >/dev/null 2>&1; then
    log "sha256sum not found — required to verify the checksum"
    exit 1
fi
if ! command -v tar >/dev/null 2>&1; then
    log "tar not found — required to extract the release archive"
    exit 1
fi

# Serialize the weekly timer and a manual run: never overlap (#592).
exec 9>"$LOCK_PATH"
if ! flock -n 9; then
    log "another installer run is already in progress ($LOCK_PATH)"
    exit 1
fi

TMP_DIR="$(mktemp -d)"
chmod 700 "$TMP_DIR"
trap 'rm -rf "$TMP_DIR"' EXIT

# Resolve the latest published, non-draft, non-prerelease release with a
# version-shaped tag before any download URL is constructed (fail closed).
if ! curl -fsSL --proto '=https' --tlsv1.2 --retry 3 \
    -o "$TMP_DIR/release.json" \
    "https://api.github.com/repos/${UPSTREAM_REPO}/releases/latest"; then
    log "could not resolve the latest release of ${UPSTREAM_REPO}"
    exit 1
fi
RELEASE_VERSION="$(python3 - "$TMP_DIR/release.json" <<'PY'
import json
import re
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
except (OSError, json.JSONDecodeError) as exc:
    print(f"release metadata unreadable: {exc}", file=sys.stderr)
    sys.exit(1)
if not isinstance(data, dict):
    print("release metadata is not an object", file=sys.stderr)
    sys.exit(1)
if data.get("draft") is not False or data.get("prerelease") is not False:
    print("latest release is a draft or a prerelease", file=sys.stderr)
    sys.exit(1)
tag = data.get("tag_name")
if not isinstance(tag, str):
    print("latest release has no tag name", file=sys.stderr)
    sys.exit(1)
match = re.fullmatch(r"v([0-9]+\.[0-9]+\.[0-9]+)", tag)
if not match:
    print(f"release tag {tag!r} is not version-shaped (vX.Y.Z)", file=sys.stderr)
    sys.exit(1)
print(match.group(1))
PY
)"

# Installed version: equal is an idempotent no-op, a newer installed version
# is never downgraded (logged no-op).
INSTALLED_VERSION=""
if [ -x "$BIN_PATH" ]; then
    INSTALLED_VERSION="$("$BIN_PATH" --version 2>/dev/null | sed -n 's/^Version: \([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -n1 || true)"
fi
if [ -n "$INSTALLED_VERSION" ]; then
    if [ "$INSTALLED_VERSION" = "$RELEASE_VERSION" ]; then
        log "github-mcp-server $RELEASE_VERSION already installed at $BIN_PATH (no-op)"
        rm -f "$MARKER_PATH"
        exit 0
    fi
    NEWEST="$(printf '%s\n%s\n' "$RELEASE_VERSION" "$INSTALLED_VERSION" | sort -V | tail -n1)"
    if [ "$NEWEST" = "$INSTALLED_VERSION" ]; then
        log "installed github-mcp-server $INSTALLED_VERSION is newer than latest release $RELEASE_VERSION (no-op, no downgrade)"
        exit 0
    fi
fi

# Network isolation is mandatory for the pre-activation tool-list check; a
# missing tool is a fail-closed stop (C4, MADR-0038).
if ! command -v unshare >/dev/null 2>&1; then
    log "unshare not found — network isolation unavailable; keeping previous binary"
    write_marker "unshare not found — network isolation unavailable"
    exit 1
fi

RELEASE_URL="https://github.com/${UPSTREAM_REPO}/releases/download/v${RELEASE_VERSION}"
CHECKSUMS="github-mcp-server_${RELEASE_VERSION}_checksums.txt"

log "downloading github-mcp-server $RELEASE_VERSION from the fixed release URLs"
if ! curl -fsSL --proto '=https' --tlsv1.2 --retry 3 \
    -o "$TMP_DIR/$ARTIFACT" "$RELEASE_URL/$ARTIFACT"; then
    log "download of $ARTIFACT failed; keeping previous binary"
    write_marker "release tarball download failed"
    exit 1
fi
if ! curl -fsSL --proto '=https' --tlsv1.2 --retry 3 \
    -o "$TMP_DIR/$CHECKSUMS" "$RELEASE_URL/$CHECKSUMS"; then
    log "download of $CHECKSUMS failed; keeping previous binary"
    write_marker "checksums file download failed"
    exit 1
fi

# Verify the downloaded tarball against the exact asset name in the release
# checksums file BEFORE anything is extracted or executed.
PUBLISHED_SHA256="$(awk -v f="$ARTIFACT" '$2 == f { count++; hash = $1 } END { if (count == 1) print hash }' "$TMP_DIR/$CHECKSUMS")"
if [ -z "$PUBLISHED_SHA256" ] || [ "${#PUBLISHED_SHA256}" -ne 64 ] || printf '%s' "$PUBLISHED_SHA256" | grep -q '[^0-9a-f]'; then
    log "$ARTIFACT missing or ambiguous in the published checksums file; keeping previous binary"
    write_marker "asset missing or ambiguous in the checksums file"
    exit 1
fi
if ! printf '%s  %s\n' "$PUBLISHED_SHA256" "$TMP_DIR/$ARTIFACT" | sha256sum -c --quiet - >/dev/null 2>&1; then
    log "SHA256 mismatch for downloaded $ARTIFACT; keeping previous binary"
    write_marker "checksum mismatch for the release tarball"
    exit 1
fi

# Verify the build attestation of the raw tarball with the expected signer
# workflow and release tag; fail closed when gh cannot perform the check.
verify_build_attestation "$TMP_DIR/$ARTIFACT"
log "download verified against the same release checksums and build attestation (the reviewed inventory is the trust anchor)"

EXTRACT_DIR="$TMP_DIR/extract"
mkdir -p "$EXTRACT_DIR"
if ! tar -xzf "$TMP_DIR/$ARTIFACT" -C "$EXTRACT_DIR"; then
    log "could not extract $ARTIFACT; keeping previous binary"
    write_marker "archive extraction failed"
    exit 1
fi
NEW_BIN="$EXTRACT_DIR/github-mcp-server"
if [ ! -x "$NEW_BIN" ]; then
    log "extracted archive does not contain an executable github-mcp-server; keeping previous binary"
    write_marker "archive missing the github-mcp-server binary"
    exit 1
fi

# Pre-activation tool-list check: initialize + tools/list only, for the three
# configured server commands, in an emptied environment and private temp dir,
# without network (unshare -rn), with a fixed timeout, compared exactly in
# both directions with the committed inventory (#592 part 2).
if ! python3 - "$NEW_BIN" "$SERVERS_FIXTURE" "$INVENTORY_PATH" >"$TMP_DIR/toolcheck.log" 2>&1 <<'PY'
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

new_bin, servers_path, inventory_path = sys.argv[1], sys.argv[2], sys.argv[3]

try:
    with open(servers_path, encoding="utf-8") as handle:
        servers = json.load(handle)["servers"]
    with open(inventory_path, encoding="utf-8") as handle:
        inventory = json.load(handle)
    expected = inventory["commands"]
except (OSError, KeyError, json.JSONDecodeError) as exc:
    print(f"cannot read the servers fixture or the committed inventory: {exc}", file=sys.stderr)
    sys.exit(1)
if not isinstance(servers, dict) or not isinstance(expected, dict) or set(servers) != set(expected):
    print("servers fixture and committed inventory do not name the same server commands", file=sys.stderr)
    sys.exit(1)

unshare = shutil.which("unshare")
if unshare is None:
    print("network isolation unavailable: unshare not found", file=sys.stderr)
    sys.exit(1)


def scrubbed_env(home):
    return {"HOME": home, "PATH": "/usr/bin:/bin", "TMPDIR": home, "LANG": "C.UTF-8"}


probe_home = tempfile.mkdtemp(prefix="github-mcp-probe-")
os.chmod(probe_home, 0o700)
try:
    probe = subprocess.run(
        [unshare, "-rn", "--", "true"],
        env=scrubbed_env(probe_home),
        cwd=probe_home,
        capture_output=True,
        timeout=10,
        check=False,
    )
finally:
    shutil.rmtree(probe_home, ignore_errors=True)
if probe.returncode != 0:
    print("network isolation unavailable: unshare -rn failed; refusing to activate", file=sys.stderr)
    sys.exit(1)

TIMEOUT = 30
failures = []
for name in sorted(servers):
    entry = servers[name]
    arguments = entry.get("command") if isinstance(entry, dict) else None
    if not isinstance(arguments, list) or not arguments or not all(isinstance(arg, str) for arg in arguments):
        failures.append(f"{name}: fixture command is malformed")
        continue
    command = [new_bin, *arguments[1:]]
    sandbox = tempfile.mkdtemp(prefix="github-mcp-tools-")
    os.chmod(sandbox, 0o700)
    proc = None
    try:
        proc = subprocess.Popen(
            [unshare, "-rn", "--", *command],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=scrubbed_env(sandbox),
            cwd=sandbox,
            start_new_session=True,
        )
        messages = (
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "home-installer-tool-check", "version": "0"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        for message in messages:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        deadline = time.monotonic() + TIMEOUT
        names = None
        answered = False
        assert proc.stdout is not None
        while time.monotonic() < deadline:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            ready, _, _ = select.select([proc.stdout], [], [], remaining)
            if not ready:
                break
            line = proc.stdout.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(message, dict) or message.get("id") != 2:
                continue
            answered = True
            if "error" in message:
                failures.append(f"{name}: tools/list returned a JSON-RPC error")
                break
            result = message.get("result")
            tools = result.get("tools") if isinstance(result, dict) else None
            if not isinstance(tools, list):
                failures.append(f"{name}: tools/list carried no tools array")
                break
            collected = []
            malformed = False
            for tool in tools:
                if not isinstance(tool, dict) or not isinstance(tool.get("name"), str) or not tool["name"]:
                    malformed = True
                    break
                collected.append(tool["name"])
            if malformed:
                failures.append(f"{name}: tools/list returned a malformed tool entry")
                break
            names = collected
            break
        if not answered and names is None:
            if not any(failure.startswith(f"{name}:") for failure in failures):
                failures.append(f"{name}: no tools/list response within {TIMEOUT}s")
            continue
        if names is None:
            continue
        if len(set(names)) != len(names):
            failures.append(f"{name}: tools/list returned duplicate tool names")
            continue
        measured = set(names)
        wanted = set(expected[name])
        added = sorted(measured - wanted)
        removed = sorted(wanted - measured)
        if added or removed:
            failures.append(
                f"{name}: tool list differs — added {', '.join(added) or 'none'}; "
                f"removed {', '.join(removed) or 'none'}"
            )
        else:
            print(f"{name}: {len(measured)} tools match the committed inventory")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        if proc is not None:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None:
                    try:
                        stream.close()
                    except OSError:
                        pass
        shutil.rmtree(sandbox, ignore_errors=True)

if failures:
    print("tool list check failed:", file=sys.stderr)
    for failure in failures:
        print(f"  {failure}", file=sys.stderr)
    sys.exit(1)
PY
then
    cat "$TMP_DIR/toolcheck.log" >&2
    {
        printf 'held back github-mcp-server %s: tool list check failed\n' "$RELEASE_VERSION"
        cat "$TMP_DIR/toolcheck.log"
    } > "${MARKER_PATH}.tmp"
    chmod 600 "${MARKER_PATH}.tmp"
    mv -f "${MARKER_PATH}.tmp" "$MARKER_PATH"
    log "keeping previous binary"
    exit 1
fi
cat "$TMP_DIR/toolcheck.log" >&2

# Atomic activation: stage in the target directory, keep the immediately
# previous binary as the rollback copy, write the 0600 local record, then
# rename into place. Nothing is modified before all checks have passed.
STAGE_PATH="$BIN_DIR/.github-mcp-server.new.$$"
install -m 0755 "$NEW_BIN" "$STAGE_PATH"

ROLLBACK_TMP=""
if [ -x "$BIN_PATH" ]; then
    ROLLBACK_TMP="$STATE_DIR/.github-mcp-server.rollback.$$"
    install -m 0755 "$BIN_PATH" "$ROLLBACK_TMP"
fi

RECORD_TMP="$STATE_DIR/.github-mcp-installed.json.$$"
python3 - "$RECORD_TMP" "$RELEASE_VERSION" "$PUBLISHED_SHA256" "$ARTIFACT" <<'PY'
import datetime
import json
import os
import sys

path, version, sha256, artifact = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
record = {
    "version": version,
    "sha256": sha256,
    "asset": artifact,
    "source_tag": f"v{version}",
    "attestation": "verified",
    "tool_lists": "matched",
    "installed_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
}
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as handle:
    json.dump(record, handle, indent=2)
    handle.write("\n")
os.chmod(path, 0o600)
PY

if [ -n "$ROLLBACK_TMP" ]; then
    mv -f "$ROLLBACK_TMP" "$ROLLBACK_PATH"
fi
mv -f "$STAGE_PATH" "$BIN_PATH"
mv -f "$RECORD_TMP" "$RECORD_PATH"
rm -f "$MARKER_PATH"

log "installed github-mcp-server $RELEASE_VERSION at $BIN_PATH (checksum and attestation verified, tool lists matched, rollback copy at $ROLLBACK_PATH)"
